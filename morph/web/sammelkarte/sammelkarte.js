// The collection card: gathers everything and asks once. Every file is a little sheet; after a yes
// the sheets fly to the figure, on undo they come back.
// In: show(d), exclude(ids, sentence), include(ids), heard(text), start(ids), progress(ids),
// finish(d), undo(ids), hide(), moveFigure(x, y, r).
// Out: SAMMELKARTE.onMessage = d => ..., with { art: 'ja' | 'nein' | 'heraus' | 'hinein' | 'gruppe'
// | 'rueckgaengig' | 'flaechen', id, ... }.
// Options: maxShare, how much of the screen it may cover in each direction; onSwallow(share),
// called when a sheet has reached a figure on the same page; isStandalone = false on the stage,
// where it listens to no click or key itself.
// For the stage: clickAreas(), click(was), pointAt(x, y), scroll(x, y, dy), pressKey(name). The
// window lets the mouse through, so the card only says where its buttons are.
// It only displays and never acts. Nothing counts as done before the core has reported it: the
// sheets fly in step with progress(), and what stays behind is listed.
// Everything from outside is inserted as text. Characters one could not see are made visible,
// because they can hide the real name of a file.
(() => {
  'use strict';
  const SETTLE_MS = 700,
    MAX_IN_AIR = 45,
    ROW_HEIGHT = 36,
    LIST_HEIGHT = 182,
    LIST_MIN_HEIGHT = 110,
    FLAT_UP_TO = 5,
    GRAINS_ABOVE = 150,
    CLUSTERS_ABOVE = 600,
    GAP = 14,
    MARGIN = 16,
    WIDTH = 436;

  // Texts. Pairs are singular and plural. {n} is the number, {r} the rest.
  const TEXTS = {
    de: {
      ding: {
        dateien: ['Datei', 'Dateien'],
        nachrichten: ['Nachricht', 'Nachrichten'],
        befehle: ['Befehl', 'Befehle'],
      },
      frage: {
        papierkorb: ['Datei in den Papierkorb?', 'Dateien in den Papierkorb?'],
        verschieben: ['Datei verschieben?', 'Dateien verschieben?'],
        senden: ['Nachricht senden?', 'Nachrichten senden?'],
        ausfuehren: ['Befehl im Terminal ausführen?', 'Befehle im Terminal ausführen?'],
      },
      laeuft: {
        papierkorb: ['wird weggeräumt', 'werden weggeräumt'],
        verschieben: ['wird verschoben', 'werden verschoben'],
        senden: ['wird gesendet', 'werden gesendet'],
        ausfuehren: ['wird ausgeführt', 'werden ausgeführt'],
        sonst: ['ist in Arbeit', 'sind in Arbeit'],
      },
      da: {
        papierkorb: 'im Papierkorb',
        verschieben: 'verschoben',
        senden: 'gesendet',
        ausfuehren: 'ausgeführt',
        sonst: 'erledigt',
      },
      nicht: {
        papierkorb: ['liess sich nicht löschen', 'liessen sich nicht löschen'],
        verschieben: ['liess sich nicht verschieben', 'liessen sich nicht verschieben'],
        senden: ['ging nicht hinaus', 'gingen nicht hinaus'],
        ausfuehren: ['lief nicht durch', 'liefen nicht durch'],
        sonst: ['ging nicht', 'gingen nicht'],
      },
      mindestens: 'mindestens {g}',
      bleibt: ['{n} bleibt', '{n} bleiben'],
      bleibtwort: 'bleibt',
      jaalle: 'Ja, alle {n}',
      jadiese: 'Ja, diese {n}',
      jaeine: { dateien: 'Ja, die eine', nachrichten: 'Ja, die eine', befehle: 'Ja, den einen' },
      ja: 'Ja',
      nein: 'Nein',
      nichts: 'Nichts ausgewählt',
      sagen: 'Taste halten und sagen: {a}, {b} oder {c}',
      zitat: '„{t}“',
      ausserpdf: 'Ja, ausser die PDFs',
      ausserdaspdf: 'Ja, ausser das PDF',
      aussergruppe: 'Ja, ausser {g}',
      aussernach: 'Ja, ausser die zweite',
      nurbis: 'Ja, aber nur die ersten drei',
      ausserdatei: 'Ja, ausser die zweite',
      gleich: 'Geht gleich los. {k} hält an.',
      moment: 'Einen Moment',
      anhalten: 'Anhalten',
      haeltan: 'Wird angehalten',
      heraus: 'Herausnehmen: {t}',
      hinein: 'Doch mitnehmen: {t}',
      liste: 'Einträge, Leertaste nimmt einen heraus oder wieder hinein',
      gruppe: 'Gruppe: {t}',
      weiterdateien: ['noch {n} weiter unten', 'noch {n} weiter unten'],
      weiternachrichten: 'Weiter unten kommt noch Text',
      weiterbefehle: 'Weiter unten kommt noch mehr',
      weitergruppen: 'Weiter unten kommt noch mehr',
      hoch: 'Zurück nach oben',
      korn: 'Ein Korn steht für bis zu {n} Dateien',
      verdeckt: [
        '{n} Name enthält Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.',
        '{n} Namen enthalten Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.',
      ],
      verdecktsonst: 'Der Text enthält Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.',
      zeichen: 'unsichtbares Zeichen {c}',
      ganz: '{n} {ding} {da}',
      teil: '{n} {da}, {r} {nicht}',
      abbruch: ['{n} {da}, {r} bleibt', '{n} {da}, {r} bleiben'],
      garnicht: '{r} {ding} {nicht}',
      garabbruch: 'Angehalten, nichts geschehen',
      undweitere: ['und {n} weitere', 'und {n} weitere'],
      verworfen: 'Verworfen, alles bleibt',
      rueckgaengig: 'Rückgängig',
      zurueck: ['{ding} zurückgeholt', '{ding} zurückgeholt'],
      zurueckteil: '{n} zurückgeholt, {r} nicht',
    },
    en: {
      ding: {
        dateien: ['file', 'files'],
        nachrichten: ['message', 'messages'],
        befehle: ['command', 'commands'],
      },
      frage: {
        papierkorb: ['file to the Recycle Bin?', 'files to the Recycle Bin?'],
        verschieben: ['file to move?', 'files to move?'],
        senden: ['message to send?', 'messages to send?'],
        ausfuehren: ['command to run in the terminal?', 'commands to run in the terminal?'],
      },
      laeuft: {
        papierkorb: ['is being cleared away', 'are being cleared away'],
        verschieben: ['is being moved', 'are being moved'],
        senden: ['is being sent', 'are being sent'],
        ausfuehren: ['is running', 'are running'],
        sonst: ['in progress', 'in progress'],
      },
      da: {
        papierkorb: 'in the Recycle Bin',
        verschieben: 'moved',
        senden: 'sent',
        ausfuehren: 'run',
        sonst: 'done',
      },
      nicht: {
        papierkorb: ['could not be deleted', 'could not be deleted'],
        verschieben: ['could not be moved', 'could not be moved'],
        senden: ['was not sent', 'were not sent'],
        ausfuehren: ['did not finish', 'did not finish'],
        sonst: ['did not work', 'did not work'],
      },
      mindestens: 'at least {g}',
      bleibt: ['{n} stays', '{n} stay'],
      bleibtwort: 'stays',
      jaalle: 'Yes, all {n}',
      jadiese: 'Yes, these {n}',
      jaeine: {
        dateien: 'Yes, just the one',
        nachrichten: 'Yes, just the one',
        befehle: 'Yes, just the one',
      },
      ja: 'Yes',
      nein: 'No',
      nichts: 'Nothing selected',
      sagen: 'Hold the key and say: {a}, {b} or {c}',
      zitat: '“{t}”',
      ausserpdf: 'Yes, except the PDFs',
      ausserdaspdf: 'Yes, except the PDF',
      aussergruppe: 'Yes, except {g}',
      aussernach: 'Yes, except the second',
      nurbis: 'Yes, but only the first three',
      ausserdatei: 'Yes, except the second',
      gleich: 'About to start. {k} stops it.',
      moment: 'One moment',
      anhalten: 'Stop',
      haeltan: 'Stopping',
      heraus: 'Leave out: {t}',
      hinein: 'Include again: {t}',
      liste: 'Entries, space leaves one out or includes it again',
      gruppe: 'Group: {t}',
      weiterdateien: ['{n} more below', '{n} more below'],
      weiternachrichten: 'The text continues below',
      weiterbefehle: 'There is more below',
      weitergruppen: 'There is more below',
      hoch: 'Back to the top',
      korn: 'One grain stands for up to {n} files',
      verdeckt: [
        '{n} name contains characters you would not normally see. They have a yellow outline.',
        '{n} names contain characters you would not normally see. They have a yellow outline.',
      ],
      verdecktsonst:
        'The text contains characters you would not normally see. They have a yellow outline.',
      zeichen: 'invisible character {c}',
      ganz: '{n} {ding} {da}',
      teil: '{n} {da}, {r} {nicht}',
      abbruch: ['{n} {da}, {r} stays', '{n} {da}, {r} stay'],
      garnicht: '{r} {ding} {nicht}',
      garabbruch: 'Stopped, nothing was done',
      undweitere: ['and {n} more', 'and {n} more'],
      verworfen: 'Dismissed, everything stays',
      rueckgaengig: 'Undo',
      zurueck: ['{ding} brought back', '{ding} brought back'],
      zurueckteil: '{n} brought back, {r} not',
    },
  };
  const fill = (text, values = {}) => text.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '');

  // Drawings of our own, without data from outside: the only reason markup is allowed here.
  const ICONS = {
    zu: '<path d="m5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2"/>',
    ok: '<circle cx="10" cy="10" r="7.6"/><path d="m6.7 10.3 2.3 2.3 4.4-4.9"/>',
    fehl: '<circle cx="10" cy="10" r="7.6"/><path d="M10 6v4.6M10 13.7h.01"/>',
    halt: '<circle cx="10" cy="10" r="7.6"/><path d="M7 10h6"/>',
    mik: '<rect x="7.2" y="2.5" width="5.6" height="9.5" rx="2.8"/><path d="M4.2 9.6a5.8 5.8 0 0 0 11.6 0M10 15.4v2.3"/>',
    runter: '<path d="m4.8 7.6 5.2 5.2 5.2-5.2"/>',
    zurueck: '<path d="M4.4 8.2h7.2a4.2 4.2 0 0 1 0 8.4H7.4M7.6 4.8 4.2 8.2l3.4 3.4"/>',
  };
  const SHEETS = {
    // width, height, drawing
    bild: [
      28,
      21,
      '<rect class="sk-bl" x=".5" y=".5" width="27" height="20" rx="3"/><path class="sk-st" d="m4.5 16 6-6.5 4.5 4.5 3-2.8 5.5 4.8"/><circle class="sk-st" cx="20.5" cy="6.5" r="1.8"/>',
    ],
    paket: [
      22,
      22,
      '<rect class="sk-bl" x=".5" y=".5" width="21" height="21" rx="4"/><path class="sk-st" d="M11 5.5V13M7.8 10.2 11 13.3l3.2-3.1M6.5 16.5h9"/>',
    ],
    pdf: [
      20,
      25,
      '<path class="sk-bl" d="M3.5.5h9l7 7v14a3 3 0 0 1-3 3h-13a3 3 0 0 1-3-3v-18a3 3 0 0 1 3-3z"/><path class="sk-st" d="M12.5.8v6.7h6.7M5 13h10M5 16.5h10M5 20h6"/>',
    ],
    zip: [
      20,
      25,
      '<rect class="sk-bl" x=".5" y=".5" width="19" height="24" rx="3"/><path class="sk-st" d="M10 3v2M10 7.5v2M10 12v2M8 17h4v3.5H8z"/>',
    ],
    text: [
      20,
      25,
      '<rect class="sk-bl" x=".5" y=".5" width="19" height="24" rx="3"/><path class="sk-st" d="M5 6.5h10M5 10.5h7M5 14.5h10M5 18.5h5"/>',
    ],
    ordner: [
      27,
      21,
      '<path class="sk-bl" d="M3.5.5h6.2l2.6 3h11.2a3 3 0 0 1 3 3v11a3 3 0 0 1-3 3h-20a3 3 0 0 1-3-3v-14a3 3 0 0 1 3-3z"/><path class="sk-st" d="M.8 7.6h25.4"/>',
    ],
    sonst: [
      20,
      25,
      '<path class="sk-bl" d="M3.5.5h9l7 7v14a3 3 0 0 1-3 3h-13a3 3 0 0 1-3-3v-18a3 3 0 0 1 3-3z"/><path class="sk-st" d="M12.5.8v6.7h6.7"/>',
    ],
  };
  const fromMarkup = markup => {
      const template = document.createElement('template');
      template.innerHTML = markup;
      return template.content.firstChild;
    },
    templates = new Map();
  const cloneOf = (key, markup) => {
    if (!templates.has(key)) templates.set(key, fromMarkup(markup()));
    return templates.get(key).cloneNode(true);
  };
  const icon = (name, className = '') => {
    const svg = cloneOf(
      'i' + name,
      () => `<svg class="sk-i" viewBox="0 0 20 20" aria-hidden="true">${ICONS[name]}</svg>`,
    );
    if (className) svg.classList.add(className);
    return svg;
  };
  const sheetIcon = (kind, scale = 1) =>
    cloneOf(kind + scale, () => {
      const [width, height, markup] = SHEETS[kind];
      return `<svg class="sk-d" width="${(width * scale).toFixed(1)}" height="${(height * scale).toFixed(1)}" viewBox="0 0 ${width} ${height}" aria-hidden="true">${markup}</svg>`;
    });
  const el = (name, className = '', ...children) => {
    const element = document.createElement(name);
    if (className) element.className = className;
    if (name === 'button') {
      element.type = 'button';
    }
    element.append(...children);
    return element;
  };

  // Text that cannot hide anything: invisible characters and changes of direction get a frame with
  // their number. A joiner between two emojis belongs to the picture and stays.
  const HIDDEN_CHARS =
    /[\u0000-\u0008\u000B-\u001F\u007F-\u00A0\u00AD\u034F\u061C\u115F\u1160\u1680\u17B4\u17B5\u180B-\u180F\u2000-\u200F\u2028-\u202F\u205F-\u206F\u2800\u3000\u3164\uFEFF\uFFA0\uFFF0-\uFFFB]|[\u{E0000}-\u{E0FFF}]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/gu;
  const PICTOGRAPH = /\p{Extended_Pictographic}/u,
    codePoint = char => 'U+' + char.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
  function partsOf(text, allowsLines) {
    // Returns [text | { c: 'U+202E' }].
    const source = String(text ?? '').replace(/\r\n?/g, '\n'),
      parts = [];
    let from = 0;
    const take = (index, length, code) => {
      if (index > from) parts.push(source.slice(from, index));
      parts.push({ c: code });
      from = index + length;
    };
    HIDDEN_CHARS.lastIndex = 0;
    for (let match; (match = HIDDEN_CHARS.exec(source)); ) {
      if (
        match[0] === '\u200D' &&
        PICTOGRAPH.test(source.slice(Math.max(0, match.index - 3), match.index)) &&
        PICTOGRAPH.test(source.slice(match.index + 1, match.index + 3))
      )
        continue;
      if (match[0] === '\u00A0' && allowsLines) continue;
      take(match.index, match[0].length, codePoint(match[0]));
    }
    if (from < source.length) parts.push(source.slice(from));
    if (allowsLines) return parts;
    // In names, line breaks and long gaps count as well: "invoice.pdf            .exe".
    return parts.flatMap(part =>
      typeof part !== 'string'
        ? [part]
        : part
            .split(/([\n\t]| {3,})/)
            .filter(Boolean)
            .map(piece =>
              piece === '\n'
                ? { c: 'U+000A' }
                : piece === '\t'
                  ? { c: 'U+0009' }
                  : /^ {3,}$/.test(piece)
                    ? { c: `${piece.length}× U+0020` }
                    : piece,
            ),
    );
  }
  const setParts = (element, parts) => {
    element.replaceChildren(
      ...parts.map(part => {
        if (typeof part === 'string') return part;
        const mark = el('span', 'sk-verdeckt', part.c);
        mark.setAttribute('role', 'img');
        mark.setAttribute('aria-label', fill(texts.zeichen, { c: part.c }));
        return mark;
      }),
    );
    return element;
  };
  const readable = text =>
    partsOf(text)
      .map(part => (typeof part === 'string' ? part : `[${part.c}]`))
      .join('');
  const segmenter = 'Segmenter' in Intl ? new Intl.Segmenter() : null,
    graphemes = text =>
      segmenter ? Array.from(segmenter.segment(text), part => part.segment) : Array.from(text);
  function nameElement(text) {
    // Names that are too long are shortened in the middle, so the ending with its extension stays
    // visible.
    const element = el('span', 'sk-name'),
      parts = partsOf(text);
    if (parts.length === 1 && typeof parts[0] === 'string') {
      const chars = graphemes(parts[0]),
        tail = chars.length > 20 ? 14 : 0;
      if (tail) {
        element.append(
          el('span', 'sk-vorn', chars.slice(0, -tail).join('')),
          el('span', 'sk-hinten', chars.slice(-tail).join('')),
        );
        return element;
      }
    }
    const front = el('span', 'sk-vorn'),
      back = el('span', 'sk-hinten'),
      last = parts.at(-1);
    if (parts.length > 1 && typeof last === 'string') {
      const chars = graphemes(last);
      setParts(front, [...parts.slice(0, -1), chars.slice(0, -14).join('')].filter(Boolean));
      back.textContent = chars.slice(-14).join('');
      element.append(front, back);
    } else element.append(setParts(front, parts));
    return element;
  }
  const shorten = (text, limit = 34) => {
    const chars = graphemes(readable(text));
    return chars.length > limit
      ? chars.slice(0, limit - 15).join('') + '…' + chars.slice(-14).join('')
      : chars.join('');
  };

  // State. Phases: zu, fragt, gehoert (about to start), beauftragt (yes reported, no word from the
  // core yet), laeuft, fertig, zurueck.
  let texts = TEXTS.de,
    language = 'de',
    card = null,
    phase = 'zu',
    run = 0,
    readyAt = 0,
    figure = null,
    side = 'links',
    fixedAt = null,
    usesKeys = false,
    focusBefore = null,
    lastAreas = '',
    hovered = null;
  let place,
    cardElement,
    countElement,
    titleElement,
    subtitleElement,
    body,
    footer,
    pill,
    airLayer,
    bodyMore,
    warning;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)'),
    isCalm = () => reducedMotion.matches || document.hidden,
    wait = ms => new Promise(resolve => setTimeout(resolve, ms)),
    clamp = (x, min, max) => Math.min(Math.max(x, min), max);
  const API = { onMessage: null, onSwallow: null, maxShare: 0.5, isStandalone: true },
    report = message => {
      try {
        API.onMessage?.(message);
      } catch (error) {
        console.error(error);
      }
    };
  const formatCount = count => count.toLocaleString(language === 'en' ? 'en-US' : 'de-CH'),
    pluralOf = (pair, count) => pair[count === 1 ? 0 : 1],
    uiScale = () =>
      parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--s')) || 1;
  // Units of 1024, as in the Explorer.
  const formatSize = bytes => {
    for (const [unit, size] of [
      ['GB', 2 ** 30],
      ['MB', 2 ** 20],
      ['KB', 1024],
    ])
      if (bytes >= size * 0.9995) {
        const value = bytes / size;
        return (
          (unit === 'GB' || (value < 9.95 && unit === 'MB')
            ? value.toFixed(1)
            : formatCount(Math.round(value))) +
          ' ' +
          unit
        );
      }
    return formatCount(bytes) + ' Byte' + (language === 'en' && bytes !== 1 ? 's' : '');
  };
  const totalSize = entries => {
    let bytes = 0,
      isPartial = false;
    for (const entry of entries)
      if (Number.isFinite(entry.groesse)) bytes += entry.groesse;
      else isPartial = true;
    return !bytes && isPartial
      ? ''
      : isPartial
        ? fill(texts.mindestens, { g: formatSize(bytes) })
        : formatSize(bytes);
  };
  const included = () => card.all.filter(entry => !entry.isExcluded),
    wordFor = (table, count) => pluralOf(texts[table][card.action] || texts[table].sonst, count),
    doneWord = () => texts.da[card.action] || texts.da.sonst;

  function build() {
    if (place) return;
    const layer = el('div', 'sk-luft');
    layer.setAttribute('aria-hidden', 'true');
    airLayer = layer;
    place = el('div', 'sk-platz sk-sofort');
    cardElement = el('div', 'sk-karte');
    cardElement.setAttribute('role', 'dialog');
    cardElement.tabIndex = -1;
    pill = el('div', 'sk-pille');
    pill.setAttribute('role', 'status');
    place.append(cardElement);
    const pillPlace = el('div', 'sk-platz sk-sofort');
    pillPlace.append(pill);
    document.body.append(place, pillPlace, airLayer);
    if (API.isStandalone) {
      cardElement.addEventListener('click', event => {
        const button = event.target.closest('[data-was]');
        if (button) click(button.dataset.was);
      });
      pill.addEventListener('click', event => {
        const button = event.target.closest('[data-was]');
        if (button) click(button.dataset.was);
      });
      document.addEventListener('keydown', event => {
        if (
          !event.defaultPrevented &&
          !event.ctrlKey &&
          !event.altKey &&
          !event.metaKey &&
          onKey(event.key, event.shiftKey, event.repeat)
        )
          event.preventDefault();
      });
      for (const type of ['pointerdown', 'pointermove'])
        document.addEventListener(
          type,
          () => {
            if (usesKeys) {
              usesKeys = false;
              cardElement.classList.remove('sk-tasten');
              pill.classList.remove('sk-tasten');
            }
          },
          { passive: true },
        );
    }
    addEventListener('resize', () => {
      if (phase === 'zu') return;
      fixedAt = null;
      if (phase === 'fertig') placePill();
      else {
        fit();
        placeCard();
      }
    });
  }

  // Showing the card.
  function show(message) {
    const kind = message.art in TEXTS.de.ding ? message.art : 'dateien',
      raw = message.gruppen || [{ id: 'alle', name: null, eintraege: message.eintraege || [] }],
      all = [],
      byId = new Map();
    const groups = raw
      .map(group => ({
        id: group.id,
        name: group.name,
        name1: group.name1,
        entries: group.eintraege.map(data => {
          if (byId.has(data.id))
            throw new TypeError(`Sammelkarte: Die id ${data.id} kommt zweimal vor`);
          const entry = {
            ...data,
            index: all.length,
            art: Object.hasOwn(SHEETS, data.art) ? data.art : 'sonst',
            isExcluded: false,
            showsExcluded: false,
            isDone: false,
            showsGone: false,
          };
          byId.set(data.id, entry);
          all.push(entry);
          return entry;
        }),
      }))
      .filter(group => group.entries.length);
    // an empty question would be a yes to nothing
    if (!all.length) throw new TypeError('Sammelkarte: Es gibt nichts zu fragen');
    build();
    reset();
    run++;
    phase = 'fragt';
    language = message.sprache === 'en' ? 'en' : 'de';
    texts = TEXTS[language];
    card = {
      id: message.id,
      kind,
      action:
        message.aktion || { nachrichten: 'senden', befehle: 'ausfuehren' }[kind] || 'papierkorb',
      title: message.titel,
      subtitle: message.unter,
      keys: { ja: '', nein: 'Esc', ...message.tasten },
      sayHint: message.sagen,
      all,
      byId,
      groups,
      isGrouped: kind === 'dateien' && all.length > FLAT_UP_TO,
      openGroup: null,
      activeIndex: 0,
      sheets: [],
      saidText: '',
      startsSoon: false,
      queue: [],
      peak: 0,
      inAir: 0,
      isPumping: false,
      outcome: null,
      afterwards: null,
      clearing: 0,
      isStopping: false,
      shownCount: all.length,
      positions: new Map(),
    };
    card.hiddenCount = all.filter(entry => {
      const content =
        kind === 'befehle'
          ? entry.befehl
          : kind === 'nachrichten'
            ? [entry.name, entry.text].join('\n')
            : entry.name;
      return partsOf(content, kind !== 'dateien').some(part => typeof part !== 'string');
    }).length;
    countElement = el('div', 'sk-zahl');
    titleElement = el('b');
    titleElement.id = 'sk-titel';
    subtitleElement = el('small');
    cardElement.setAttribute('aria-labelledby', 'sk-titel');
    cardElement.lang = language === 'en' ? 'en' : 'de-CH';
    pill.lang = cardElement.lang;
    body = el('div', 'sk-mitte');
    bodyMore = moreButton('mitte');
    warning = el(
      'div',
      'sk-warn',
      icon('fehl'),
      el(
        'span',
        '',
        kind === 'dateien'
          ? fill(pluralOf(texts.verdeckt, card.hiddenCount), { n: formatCount(card.hiddenCount) })
          : texts.verdecktsonst,
      ),
    );
    if (card.hiddenCount) body.append(warning);
    footer = el('div', 'sk-fuss');
    if (card.isGrouped) body.append(...groups.map(groupElement));
    else {
      const flat = el('div', 'sk-flach');
      flat.append(
        ...all.map(
          kind === 'dateien'
            ? entry => fileRow(entry)
            : kind === 'nachrichten'
              ? messageRow
              : commandRow,
        ),
      );
      body.append(flat);
    }
    if (card.isGrouped) {
      card.legend = el('p', 'sk-legende');
      body.append(card.legend);
    }
    body.addEventListener(
      'scroll',
      () => {
        updateMoreButtons();
        reportAreasSoon();
      },
      { passive: true },
    );
    cardElement.className = 'sk-karte';
    cardElement.dataset.art = kind;
    cardElement.replaceChildren(
      el('div', 'sk-kopf', countElement, el('div', '', titleElement, subtitleElement)),
      body,
      bodyMore,
      footer,
    );
    pill.classList.remove('sk-da');
    countElement.textContent = formatCount(all.length);
    setPhase('fragt');
    updateTexts();
    fixedAt = null;
    if (card.isGrouped) {
      cardElement.classList.add('sk-misst');
      const widest = Math.max(...groups.map(group => group.title.offsetWidth));
      cardElement.classList.remove('sk-misst');
      body.style.setProperty('--sk-spalte', clamp(widest + 1, 158, 188) + 'px');
    }
    fit();
    place.classList.add('sk-sofort');
    placeCard();
    cardElement.offsetWidth;
    cardElement.classList.add('sk-da');
    settle();
    // Otherwise it would take the keys away from another window.
    if (API.isStandalone && document.hasFocus()) {
      focusBefore = document.activeElement;
      cardElement.focus({ preventScroll: true });
    }
  }
  function groupElement(group, index) {
    const title = el('b'),
      details = el('small'),
      field = el('span', 'sk-feld'),
      header = el('button', 'sk-g', el('span', '', title, details), field, icon('runter'));
    field.setAttribute('aria-hidden', 'true');
    header.dataset.was = 'gruppe:' + group.id;
    header.setAttribute('aria-expanded', 'false');
    Object.assign(group, { header, title, details, field, index });
    group.element = el('div', 'sk-gruppe', header);
    return group.element;
  }
  const toggleButton = entry => {
    const button = el('button', 'sk-x');
    button.dataset.was = 'zeile:' + entry.id;
    button.tabIndex = card.kind === 'dateien' && card.isGrouped ? -1 : 0;
    return button;
  };
  function fileRow(entry) {
    const sheet = sheetIcon(entry.art, 0.8),
      row = el('div', 'sk-z', el('span', 'sk-sym', sheet), nameElement(entry.name), el('em'));
    row.dataset.was = 'zeile:' + entry.id;
    row.title = readable(entry.name);
    row.append(toggleButton(entry));
    if (!card.isGrouped) entry.row = row;
    entry.ownSheet = { element: sheet, entries: [entry] };
    if (!card.isGrouped) card.sheets.push(entry.ownSheet);
    updateRow(row, entry);
    return row;
  }
  function messageRow(entry) {
    const header = el(
      'div',
      '',
      setParts(el('b'), partsOf(entry.name)),
      el('small', '', readable(entry.kanal || '')),
      el('small', 'sk-bleibt-wort'),
      toggleButton(entry),
    );
    entry.row = el('div', 'sk-n', header, setParts(el('p'), partsOf(entry.text, true)));
    updateRow(entry.row, entry);
    return entry.row;
  }
  function commandRow(entry) {
    const parts = partsOf(entry.befehl, true).flatMap(part =>
        typeof part === 'string'
          ? part
              .split(/(\n)/)
              .filter(Boolean)
              .map(piece => (piece === '\n' ? { c: '↵' } : piece))
          : [part],
      ),
      code = el('code');
    setParts(code, parts);
    for (const mark of code.querySelectorAll('.sk-verdeckt'))
      if (mark.textContent === '↵') mark.after('\n');
    entry.row = el(
      'div',
      'sk-c',
      el('i', '', String(entry.index + 1)),
      code,
      el('span', 'sk-bleibt-wort'),
      el('small', '', readable(entry.erklaerung || '')),
      toggleButton(entry),
    );
    updateRow(entry.row, entry);
    return entry.row;
  }
  function updateRow(row, entry) {
    row.classList.toggle('sk-bleibt', entry.showsExcluded);
    const place = row.querySelector('em'),
      button = row.querySelector('.sk-x'),
      word = row.querySelector('.sk-bleibt-wort');
    if (place)
      place.textContent = entry.showsExcluded
        ? texts.bleibtwort
        : Number.isFinite(entry.groesse)
          ? formatSize(entry.groesse)
          : '';
    if (word) word.textContent = entry.showsExcluded ? texts.bleibtwort : '';
    if (button) {
      button.replaceChildren(icon(entry.showsExcluded ? 'zurueck' : 'zu'));
      button.setAttribute(
        'aria-label',
        fill(entry.showsExcluded ? texts.hinein : texts.heraus, {
          t: readable(entry.name ?? entry.befehl),
        }),
      );
      button.hidden = !['fragt', 'gehoert'].includes(phase);
    }
    if (card?.isGrouped) row.setAttribute('aria-selected', String(!entry.showsExcluded));
    if (entry.ownSheet && row.contains(entry.ownSheet.element)) updateSheet(entry.ownSheet);
  }
  function updateSheet(sheet) {
    let excluded = 0,
      gone = 0;
    for (const entry of sheet.entries) {
      if (entry.showsExcluded) excluded++;
      else if (entry.showsGone) gone++;
    }
    const total = sheet.entries.length;
    sheet.element.classList.toggle('sk-raus', excluded === total);
    sheet.element.classList.toggle('sk-teils', excluded > 0 && excluded < total);
    sheet.element.classList.toggle('sk-fort', gone > 0 && excluded + gone === total);
  }

  // Header, groups and button always say the same: what is included and what stays.
  function updateTexts(withCount = false) {
    const staying = card.all.filter(entry => !entry.showsExcluded),
      count = staying.length,
      excluded = card.all.length - count,
      isAsking = ['fragt', 'gehoert', 'beauftragt'].includes(phase);
    if (withCount) countTo(count);
    if (isAsking) {
      titleElement.textContent =
        card.title ||
        (texts.frage[card.action]
          ? pluralOf(texts.frage[card.action], count)
          : pluralOf(texts.ding[card.kind], count) + '?');
      const size = card.kind === 'dateien' ? totalSize(staying) : '',
        excludedText = excluded
          ? fill(pluralOf(texts.bleibt, excluded), { n: formatCount(excluded) })
          : '';
      subtitleElement.textContent = [
        card.subtitle && !excluded ? readable(card.subtitle) : '',
        size && count ? size : '',
        excludedText,
      ]
        .filter(Boolean)
        .join(', ');
    }
    if (card.isGrouped)
      for (const group of card.groups) {
        const present = group.entries.filter(entry => !entry.showsExcluded),
          missing = group.entries.length - present.length;
        group.title.textContent = `${formatCount(present.length)} ${readable(group.name == null ? pluralOf(texts.ding.dateien, present.length) : (present.length === 1 && group.name1) || group.name)}`;
        group.details.textContent = [
          present.length ? totalSize(present) : '',
          missing ? fill(pluralOf(texts.bleibt, missing), { n: formatCount(missing) }) : '',
        ]
          .filter(Boolean)
          .join(', ');
      }
    const yes = footer.querySelector('.sk-ja>span');
    if (yes) {
      const total = card.all.length;
      yes.textContent = !count
        ? texts.nichts
        : total === 1
          ? texts.ja
          : !excluded
            ? fill(texts.jaalle, { n: formatCount(count) })
            : count === 1
              ? texts.jaeine[card.kind]
              : fill(texts.jadiese, { n: formatCount(count) });
      yes.parentNode.setAttribute('aria-disabled', String(!count));
      yes.parentNode.querySelector('small')?.toggleAttribute('hidden', !count);
    }
  }
  let countRun = 0;
  function countTo(target, duration = 340) {
    // Counts instead of jumping.
    const start = card.shownCount,
      current = ++countRun,
      startedAt = performance.now(),
      done = () => {
        if (current === countRun) {
          countRun++;
          card.shownCount = target;
          countElement.textContent = formatCount(target);
        }
      };
    if (isCalm() || start === target || !duration) return done();
    (function step() {
      if (current !== countRun) return;
      const progress = Math.min((performance.now() - startedAt) / duration, 1);
      if (progress >= 1) return done();
      card.shownCount = Math.round(start + (target - start) * (1 - (1 - progress) ** 2));
      countElement.textContent = formatCount(card.shownCount);
      requestAnimationFrame(step);
    })();
    setTimeout(done, duration + 80);
  }

  // The footer.
  function exampleSentence() {
    if (typeof card.sayHint === 'string') return card.sayHint;
    if (card.sayHint) return card.sayHint.bsp;
    const count = card.all.length;
    if (count < 2) return '';
    if (card.kind === 'nachrichten') return texts.aussernach;
    if (card.kind === 'befehle') return count > 3 ? texts.nurbis : texts.aussernach;
    const pdfs = card.all.filter(entry => entry.art === 'pdf').length;
    if (pdfs && pdfs < count) return pdfs === 1 ? texts.ausserdaspdf : texts.ausserpdf;
    return texts.ausserdatei;
  }
  function renderFooter() {
    const focused = document.activeElement?.dataset?.was,
      hadFocus = footer.contains(document.activeElement);
    footer.replaceChildren();
    const button = (action, className, label, key) => {
        const element = el('button', className, el('span', '', label));
        if (key) element.append(el('small', '', key));
        element.dataset.was = action;
        return element;
      },
      quote = text => el('b', '', fill(texts.zitat, { t: text }));
    const sentence = (pattern, values) => {
        const element = el('div', 'sk-sag');
        element.append(
          ...pattern
            .split(/(\{\w\})/)
            .map(part => (/^\{\w\}$/.test(part) ? values[part[1]] : part)),
        );
        return element;
      },
      escape = () => el('b', '', card.keys.nein || 'Esc'),
      saidElement = () =>
        el(
          'div',
          'sk-gehoert',
          icon('mik'),
          el('span', '', fill(texts.zitat, { t: readable(card.saidText) })),
        );
    if (phase === 'gehoert') {
      const line = sentence(texts.gleich, { k: escape() });
      line.classList.add('sk-immer');
      footer.append(saidElement(), line);
    } else if (phase === 'fragt') {
      if (card.saidText) footer.append(saidElement());
      if (card.note) footer.append(el('div', 'sk-hinweis', readable(card.note)));
      footer.append(
        el(
          'div',
          'sk-knoepfe',
          button('ja', 'sk-ja', '', card.keys.ja),
          button('nein', 'sk-nein', texts.nein, card.keys.nein),
        ),
      );
      const example = exampleSentence();
      if (card.sayHint !== false && example && !card.saidText)
        footer.append(
          sentence(card.sayHint?.muster || texts.sagen, {
            a: quote(texts.ja),
            b: quote(texts.nein),
            c: quote(example),
          }),
        );
    } else if (phase === 'beauftragt' || phase === 'laeuft') {
      const stop = button(
        'anhalten',
        'sk-anhalten',
        card.isStopping ? texts.haeltan : texts.anhalten,
        card.isStopping ? '' : card.keys.nein,
      );
      if (card.isStopping) stop.setAttribute('aria-disabled', 'true');
      footer.append(el('div', 'sk-knoepfe', stop));
      if (card.saidText) footer.prepend(saidElement());
    }
    if (hadFocus)
      (footer.querySelector(`[data-was="${CSS.escape(focused || '')}"]`) || cardElement).focus({
        preventScroll: true,
      });
  }
  function setPhase(next) {
    phase = next;
    if (!card) return;
    cardElement.classList.toggle('sk-ruhig', !['fragt', 'gehoert'].includes(next));
    cardElement.setAttribute('aria-busy', String(['beauftragt', 'laeuft'].includes(next)));
    renderFooter();
    if (next !== 'fragt' && next !== 'gehoert')
      for (const button of cardElement.querySelectorAll('.sk-x')) button.hidden = true;
  }

  // Placement: beside the figure, never over it, at most half the screen in each direction. What
  // does not fit scrolls inside.
  // Aurora lives above the taskbar, so the card beside her must not lie on it either
  const bottomEdge = () => (typeof floorY === 'function' ? floorY() : innerHeight);
  const figurePlace = () => figure || { x: innerWidth - 110, y: innerHeight * 0.6, radius: 60 };
  function frameFor(wanted) {
    // Side, maximum width and maximum height in page pixels.
    const figure = figurePlace(),
      viewWidth = innerWidth,
      viewHeight = innerHeight,
      left = figure.x - figure.radius - GAP - MARGIN,
      right = viewWidth - figure.x - figure.radius - GAP - MARGIN,
      width = Math.min(
        wanted,
        Math.max(viewWidth * API.maxShare, Math.min(320, viewWidth - 2 * MARGIN)),
      ),
      height = Math.max(viewHeight * API.maxShare, Math.min(300, viewHeight - 2 * MARGIN)),
      preferred = figure.x > viewWidth / 2 ? 'links' : 'rechts',
      other = preferred === 'links' ? 'rechts' : 'links',
      free = { links: left, rechts: right };
    for (const side of [preferred, other]) if (free[side] >= width) return { side, width, height };
    if (free[preferred] >= Math.min(width, 300))
      return { side: preferred, width: free[preferred], height };
    const above = figure.y - figure.radius - GAP - MARGIN,
      below = viewHeight - figure.y - figure.radius - GAP - MARGIN,
      side = above >= below ? 'oben' : 'unten';
    return {
      side,
      width: Math.min(width, viewWidth - 2 * MARGIN),
      height: Math.min(height, Math.max(above, below)),
    };
  }
  function fit() {
    // As large as designed if it fits, otherwise denser step by step.
    if (!card) return;
    const scale = uiScale(),
      frame = frameFor(WIDTH * scale),
      group = card.openGroup;
    side = frame.side;
    cardElement.style.zoom = scale === 1 ? '' : scale;
    cardElement.style.width = Math.floor(frame.width / scale) + 'px';
    cardElement.style.maxHeight = Math.floor(frame.height / scale) + 'px';
    for (const name of ['links', 'rechts', 'oben', 'unten']) {
      cardElement.classList.toggle('sk-' + name, name === side);
      pill.classList.toggle('sk-' + name, name === side);
    }
    const overflow = () => body.scrollHeight - body.clientHeight,
      fullHeight = group ? group.entries.length * ROW_HEIGHT + 1 : 0,
      setListHeight = height => {
        group.listHeight = height;
        group.list.style.height = height + 'px';
        group.more.hidden = fullHeight <= height;
      };
    bodyMore.hidden = true;
    cardElement.classList.toggle('sk-schmal', frame.width / scale < 380);
    cardElement.dataset.eng = 0;
    if (card.kind !== 'dateien' && overflow() > 1) {
      // Text gets wider first, but only if that helps. Only then does it scroll.
      const widths = [WIDTH, 540, 620].map(width => {
          cardElement.style.width = Math.floor(frameFor(width * scale).width / scale) + 'px';
          return [cardElement.style.width, Math.max(0, overflow())];
        }),
        least = Math.min(...widths.map(candidate => candidate[1]));
      cardElement.style.width = widths.find(candidate => candidate[1] <= least + 2)[0];
    }
    for (let density = 0; density < (group ? 5 : 4); density++) {
      cardElement.dataset.eng = density;
      if (card.isGrouped) renderFields(density);
      if (group) {
        setListHeight(Math.min(LIST_HEIGHT, fullHeight));
        if (overflow() > 1) {
          const height = Math.max(
            Math.min(fullHeight, LIST_MIN_HEIGHT),
            group.listHeight - overflow() - (group.more.hidden ? 32 : 0),
          );
          if (height < group.listHeight) setListHeight(height);
        }
      }
      if (overflow() <= 1) break;
    }
    if (group) renderList(group);
    card.positions.clear();
    updateMoreButtons();
  }
  // Up to 600, every sheet is a file. Above that a grain stands for 2, 5, 10, 20 ... files, and
  // says so.
  const GRAIN_STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];
  function renderFields(density) {
    const total = card.all.length,
      isGrain = total > GRAINS_ABOVE,
      target = [total <= CLUSTERS_ABOVE ? CLUSTERS_ABOVE : 500, 300, 200][Math.min(density, 2)],
      perSheet = isGrain
        ? GRAIN_STEPS.find(step => total / step <= target) || Math.ceil(total / target)
        : 1,
      layout = density >= 3 ? 'keine' : [isGrain, perSheet, isGrain ? density > 0 : density].join();
    card.legend.hidden = perSheet === 1 || density >= 3;
    card.legend.textContent = perSheet > 1 ? fill(texts.korn, { n: formatCount(perSheet) }) : '';
    if (card.layout === layout) return;
    card.layout = layout;
    card.sheets = [];
    if (layout === 'keine') {
      for (const group of card.groups) {
        group.field.replaceChildren();
        for (const entry of group.entries) entry.sheet = null;
      }
      return;
    }
    for (const group of card.groups) {
      const elements = [];
      for (let i = 0; i < group.entries.length; i += perSheet) {
        const entries = group.entries.slice(i, i + perSheet),
          element = isGrain
            ? el('i', 'sk-d sk-korn sk-k-' + entries[0].art)
            : sheetIcon(entries[0].art, density ? 0.62 : 1),
          sheet = { element, entries };
        for (const entry of entries) entry.sheet = sheet;
        updateSheet(sheet);
        card.sheets.push(sheet);
        elements.push(element);
      }
      group.field.className =
        'sk-feld' +
        (isGrain ? ' sk-viel' : density ? ' sk-klein' : '') +
        (isGrain && (density > 0 || group.entries.length / perSheet > GRAINS_ABOVE)
          ? ' sk-fein'
          : '');
      group.field.replaceChildren(...elements);
    }
  }
  function placeCard() {
    if (!card) return;
    const figure = figurePlace(),
      scale = uiScale(),
      width = cardElement.offsetWidth * scale,
      height = cardElement.offsetHeight * scale;
    let x, y;
    if (side === 'links' || side === 'rechts') {
      x =
        side === 'links' ? figure.x - figure.radius - GAP - width : figure.x + figure.radius + GAP;
      y = fixedAt ? fixedAt.y : figure.y - height / 2;
    } else {
      x = figure.x - width / 2;
      y =
        side === 'oben' ? figure.y - figure.radius - GAP - height : figure.y + figure.radius + GAP;
    }
    x = Math.round(clamp(x, MARGIN, Math.max(MARGIN, innerWidth - width - MARGIN)));
    y = Math.round(clamp(y, MARGIN, Math.max(MARGIN, bottomEdge() - height - MARGIN)));
    fixedAt = { y };
    const transform = `translate(${x}px,${y}px)`;
    if (place.style.transform !== transform) {
      place.style.transform = transform;
      card.positions.clear();
    }
    requestAnimationFrame(() => place.classList.remove('sk-sofort'));
    reportAreasSoon();
  }
  function placePill() {
    const figure = figurePlace(),
      scale = uiScale(),
      place = pill.parentNode,
      frame = frameFor((pill.querySelector('small') ? 520 : 420) * scale);
    pill.style.zoom = scale === 1 ? '' : scale;
    pill.style.maxWidth = Math.floor(frame.width / scale) + 'px';
    const width = pill.offsetWidth * scale,
      height = pill.offsetHeight * scale;
    for (const name of ['links', 'rechts', 'oben', 'unten'])
      pill.classList.toggle('sk-' + name, name === frame.side);
    const x =
        frame.side === 'links'
          ? figure.x - figure.radius - GAP - width
          : frame.side === 'rechts'
            ? figure.x + figure.radius + GAP
            : figure.x - width / 2,
      y =
        frame.side === 'oben'
          ? figure.y - figure.radius - GAP - height
          : frame.side === 'unten'
            ? figure.y + figure.radius + GAP
            : figure.y - height / 2;
    place.style.transform = `translate(${Math.round(clamp(x, MARGIN, Math.max(MARGIN, innerWidth - width - MARGIN)))}px,${Math.round(clamp(y, MARGIN, Math.max(MARGIN, bottomEdge() - height - MARGIN)))}px)`;
    reportAreasSoon();
  }
  function moveFigure(x, y, radius = 60) {
    if (![x, y, radius].every(Number.isFinite)) return;
    if (
      figure &&
      Math.abs(figure.x - x) < 1 &&
      Math.abs(figure.y - y) < 1 &&
      figure.radius === radius
    )
      return;
    figure = { x, y, radius };
    if (!place || phase === 'zu') return;
    if (phase === 'fertig') return placePill();
    fixedAt = null;
    fit();
    placeCard();
    settle();
  }
  // A yes counts only once the card is there and at rest. If the button moves, the wait starts
  // again: otherwise a click meant for something else could suddenly hit the yes.
  function settle() {
    readyAt = performance.now() + SETTLE_MS;
    clearTimeout(timers.ready);
    timers.ready = setTimeout(reportAreas, SETTLE_MS + 10);
    reportAreasSoon();
  }
  const isReady = () => performance.now() >= readyAt;
  function rearrange(change) {
    const yesBefore = footer.querySelector('.sk-ja'),
      before = yesBefore?.getBoundingClientRect();
    change();
    fit();
    placeCard();
    const yesAfter = footer.querySelector('.sk-ja'),
      after = yesAfter?.getBoundingClientRect();
    if (
      !before ||
      !after ||
      Math.abs(before.top - after.top) > 1 ||
      Math.abs(before.left - after.left) > 1
    )
      settle();
    reportAreasSoon();
  }

  // Scrolling: below every part that does not fit there is a button, so it works without a wheel.
  function moreButton(name) {
    const button = el('button', 'sk-mehr', el('span'), icon('runter'));
    button.dataset.was = 'weiter:' + name;
    button.hidden = true;
    return button;
  }
  function updateMore(button, scroller, label) {
    const remaining = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop,
      scrolls = scroller.scrollHeight - scroller.clientHeight > 1;
    button.hidden = !scrolls;
    if (!scrolls) return;
    const atEnd = remaining <= 1;
    button.classList.toggle('sk-hoch', atEnd);
    button.firstChild.textContent = atEnd ? texts.hoch : label();
  }
  function updateMoreButtons() {
    if (!card) return;
    updateMore(bodyMore, body, () =>
      card.kind === 'nachrichten'
        ? texts.weiternachrichten
        : card.kind === 'befehle'
          ? texts.weiterbefehle
          : texts.weitergruppen,
    );
    const group = card.openGroup;
    if (group)
      updateMore(group.more, group.list, () => {
        const remaining =
          group.entries.length -
          Math.floor((group.list.scrollTop + group.list.clientHeight + 4) / ROW_HEIGHT);
        return remaining < 1
          ? texts.weitergruppen
          : fill(pluralOf(texts.weiterdateien, remaining), { n: formatCount(remaining) });
      });
  }
  function pageDown(scroller) {
    const atEnd = scroller.scrollHeight - scroller.clientHeight - scroller.scrollTop <= 1;
    scroller.scrollTo({
      top: atEnd
        ? 0
        : scroller.scrollTop + scroller.clientHeight - (scroller === body ? 40 : ROW_HEIGHT),
      behavior: isCalm() ? 'auto' : 'smooth',
    });
  }

  // Unfolding a group. Even with 5000 rows only the visible ones are in the document.
  function collapse() {
    const group = card.openGroup;
    if (!group) return;
    group.header.setAttribute('aria-expanded', 'false');
    group.header.removeAttribute('aria-controls');
    group.element.classList.remove('sk-auf');
    group.list.remove();
    group.more.remove();
    group.list = group.more = null;
    card.openGroup = null;
  }
  function toggleGroup(group, open = card.openGroup !== group) {
    if (open === (card.openGroup === group)) return;
    rearrange(() => {
      collapse();
      if (open) {
        card.openGroup = group;
        card.activeIndex = 0;
        group.first = -1;
        group.list = el('div', 'sk-liste', el('div', 'sk-hoehe'));
        group.list.id = 'sk-liste';
        group.list.tabIndex = 0;
        group.list.setAttribute('role', 'listbox');
        group.list.setAttribute('aria-multiselectable', 'true');
        group.list.setAttribute('aria-label', `${group.title.textContent}. ${texts.liste}`);
        group.list.firstChild.style.height = group.entries.length * ROW_HEIGHT + 1 + 'px';
        group.more = moreButton('liste');
        group.header.setAttribute('aria-expanded', 'true');
        group.header.setAttribute('aria-controls', 'sk-liste');
        group.element.append(group.list, group.more);
        group.element.classList.add('sk-auf');
        group.list.addEventListener(
          'scroll',
          () => {
            renderList(group);
            updateMoreButtons();
            reportAreasSoon();
          },
          { passive: true },
        );
      }
    });
    if (open && body.scrollHeight - body.clientHeight > 1) {
      const bodyBox = body.getBoundingClientRect(),
        groupBox = group.element.getBoundingClientRect();
      if (groupBox.bottom > bodyBox.bottom)
        body.scrollTop += Math.min(groupBox.bottom - bodyBox.bottom, groupBox.top - bodyBox.top);
      updateMoreButtons();
    }
    report({ art: 'gruppe', id: card.id, gruppe: group.id, offen: open });
  }
  function renderList(group, force = false) {
    if (!group.list) return;
    const first = Math.max(0, Math.floor(group.list.scrollTop / ROW_HEIGHT) - 3),
      last = Math.min(group.entries.length, first + Math.ceil(group.listHeight / ROW_HEIGHT) + 7);
    if (!force && first === group.first && last === group.last) return;
    group.first = first;
    group.last = last;
    group.list.firstChild.replaceChildren(
      ...group.entries.slice(first, last).map((entry, offset) => {
        const row = fileRow(entry),
          i = first + offset;
        row.style.transform = `translateY(${i * ROW_HEIGHT}px)`;
        row.id = 'sk-z-' + entry.index;
        row.setAttribute('role', 'option');
        row.setAttribute('aria-posinset', i + 1);
        row.setAttribute('aria-setsize', group.entries.length);
        row.classList.toggle('sk-aktiv', i === card.activeIndex);
        return row;
      }),
    );
    const active = group.entries[card.activeIndex];
    if (active && card.activeIndex >= first && card.activeIndex < last)
      group.list.setAttribute('aria-activedescendant', 'sk-z-' + active.index);
    else group.list.removeAttribute('aria-activedescendant');
  }
  function activate(group, i) {
    card.activeIndex = clamp(i, 0, group.entries.length - 1);
    const top = card.activeIndex * ROW_HEIGHT,
      list = group.list;
    if (top < list.scrollTop) list.scrollTop = top;
    else if (top + ROW_HEIGHT > list.scrollTop + list.clientHeight)
      list.scrollTop = top + ROW_HEIGHT - list.clientHeight;
    renderList(group, true);
    updateMoreButtons();
  }

  // Leaving entries out and including them again.
  function showExcluded(entries) {
    const sheets = new Set();
    for (const entry of entries) {
      entry.showsExcluded = entry.isExcluded;
      if (entry.sheet) sheets.add(entry.sheet);
      if (entry.row) updateRow(entry.row, entry);
    }
    sheets.forEach(updateSheet);
    if (
      card.openGroup &&
      entries.some(
        entry =>
          entry.index >= card.openGroup.entries[0].index &&
          entry.index <= card.openGroup.entries.at(-1).index,
      )
    )
      renderList(card.openGroup, true);
  }
  function toggleEntry(entry) {
    if (!entry || !['fragt', 'gehoert'].includes(phase) || card.clearing) return;
    entry.isExcluded = !entry.isExcluded;
    showExcluded([entry]);
    updateTexts(true);
    reportAreasSoon();
    report({ art: entry.isExcluded ? 'heraus' : 'hinein', id: card.id, eintrag: entry.id });
  }
  const find = ids => {
    const found = [];
    for (const id of new Set(ids || [])) {
      const entry = card.byId.get(id);
      if (entry) found.push(entry);
    }
    return found;
  };
  async function exclude(ids, sentence, { startsSoon: startsSoon = true } = {}) {
    // "Yes, except the PDFs": counts at once, is shown one after the other.
    if (!card || !['fragt', 'gehoert'].includes(phase)) return;
    const current = run,
      entries = find(ids).filter(entry => !entry.isExcluded);
    for (const entry of entries) entry.isExcluded = true;
    card.clearing++;
    if (sentence) heard(sentence, { startsSoon });
    settle();
    if (sentence && !isCalm()) await wait(500);
    const batch = Math.max(1, Math.ceil(entries.length / MAX_IN_AIR)),
      pause = isCalm() ? 0 : entries.length > 60 ? 20 : entries.length > 20 ? 40 : 110;
    for (let i = 0; i < entries.length; i += isCalm() ? entries.length : batch) {
      if (current !== run) return;
      const part = entries.slice(i, isCalm() ? entries.length : i + batch),
        element = sheetOf(part[0]);
      if (element && !isCalm() && card.inAir < MAX_IN_AIR) flyOut(positionOf(element), part[0].art);
      showExcluded(part);
      updateTexts();
      countTo(card.all.filter(entry => !entry.showsExcluded).length, 0);
      settle();
      if (pause) await wait(pause);
    }
    if (current !== run) return;
    updateTexts(true);
    if (!isCalm() && entries.length) await wait(sentence ? 420 : 120);
    if (current !== run) return;
    card.clearing--;
    reportAreasSoon();
    if (!card.clearing && card.afterwards) {
      const next = card.afterwards;
      card.afterwards = null;
      next();
    }
  }
  function include(ids) {
    if (!card || !['fragt', 'gehoert'].includes(phase)) return;
    const entries = find(ids).filter(entry => entry.isExcluded);
    for (const entry of entries) entry.isExcluded = false;
    showExcluded(entries);
    updateTexts(true);
    reportAreasSoon();
  }
  function heard(text, { startsSoon: startsSoon = true } = {}) {
    if (!card || !['fragt', 'gehoert'].includes(phase)) return;
    card.saidText = String(text ?? '');
    rearrange(() => {
      setPhase(card.saidText && startsSoon ? 'gehoert' : 'fragt');
      updateTexts();
    });
  }

  // Something the user has to know now, above the buttons: for example why their yes did not count.
  function setNote(text) {
    if (!card || phase !== 'fragt' || (card.note || '') === (text || '')) return;
    card.note = String(text || '');
    rearrange(() => {
      renderFooter();
      updateTexts();
    });
  }

  // Start: the sheets fly in step with what the core reports.
  function start(ids) {
    if (!card || !['fragt', 'gehoert', 'beauftragt'].includes(phase)) return;
    if (card.clearing) {
      card.afterwards = () => start(ids);
      return;
    }
    // The core knows what is really included.
    if (ids) {
      const wanted = new Set(find(ids));
      if (!wanted.size) return;
      for (const entry of card.all) entry.isExcluded = !wanted.has(entry);
      showExcluded(card.all.filter(entry => entry.isExcluded !== entry.showsExcluded));
    }
    card.running = included();
    if (!card.running.length) return;
    rearrange(() => {
      collapse();
      card.saidText = '';
      setPhase('laeuft');
      updateTexts();
      titleElement.textContent = wordFor('laeuft', card.running.length);
      for (const group of card.groups)
        if (group.header) group.header.setAttribute('aria-disabled', 'true');
    });
    countTo(card.running.length, 0);
    if (card.queue.length || card.outcome) pump();
  }
  function progress(ids) {
    // Accepts only the new ones or all so far.
    if (!card || !['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(phase)) return;
    const fresh = find(ids).filter(entry => !entry.isDone);
    for (const entry of fresh) entry.isDone = true;
    if (!fresh.length) return;
    if (phase !== 'laeuft' && !card.afterwards) start();
    card.queue.push(...fresh);
    card.peak = Math.max(card.peak, card.queue.length);
    pump();
  }
  function pump() {
    if (phase !== 'laeuft' || card.isPumping) return;
    const current = run;
    card.isPumping = true;
    const step = () => {
      if (current !== run) return;
      if (!card.queue.length) {
        card.isPumping = false;
        card.peak = 0;
        if (card.outcome && !card.inAir) conclude();
        return;
      }
      const atOnce = isCalm(),
        count = atOnce
          ? card.queue.length
          : Math.max(
              1,
              Math.ceil(card.peak / 46),
              card.outcome ? Math.ceil(card.queue.length / 40) : 0,
            ),
        part = card.queue.splice(0, count),
        element = sheetOf(part[0]);
      if (card.isGrouped || card.kind === 'dateien') {
        const from = element && positionOf(element);
        showGone(part);
        if (from && !atOnce && card.inAir < MAX_IN_AIR) flyIn(from, part[0].art);
      } else
        for (const entry of part) {
          entry.showsGone = true;
          tick(entry);
        }
      countTo(card.running.filter(entry => !entry.showsGone).length, 0);
      const total = card.running.length;
      setTimeout(step, atOnce ? 0 : total > 60 ? 30 : total > 10 ? 38 : 130);
    };
    step();
  }
  function showGone(entries, isGone = true) {
    const sheets = new Set();
    for (const entry of entries) {
      entry.showsGone = isGone;
      if (entry.sheet) sheets.add(entry.sheet);
      if (!card.isGrouped && entry.ownSheet) sheets.add(entry.ownSheet);
    }
    sheets.forEach(updateSheet);
  }
  function tick(entry) {
    const row = entry.row;
    if (!row || row.querySelector('.sk-ok')) return;
    if (card.kind === 'befehle') row.firstChild.replaceChildren(icon('ok', 'sk-ok'));
    else row.querySelector('.sk-x').before(icon('ok', 'sk-ok'));
  }
  function finish(outcome = {}) {
    // { anzahl, rueckgaengig, abgebrochen }: the number comes from the core, the rest is what was
    // planned and did not happen.
    if (!card || !['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(phase)) return;
    card.outcome = { ...outcome };
    if (phase !== 'laeuft' && !card.afterwards) start();
    if (phase === 'laeuft' && !card.isPumping && !card.inAir) conclude();
  }
  async function conclude() {
    if (phase !== 'laeuft') return;
    const current = run,
      outcome = card.outcome,
      total = card.running.length,
      reported = card.running.filter(entry => entry.isDone).length,
      done = Number.isInteger(outcome.anzahl) ? clamp(outcome.anzahl, 0, total) : reported,
      remaining = total - done;
    phase = 'fertig';
    card.doneCount = done;
    if (!isCalm() && card.kind !== 'dateien') await wait(260);
    if (current !== run) return;
    cardElement.classList.remove('sk-da');
    restoreFocus();
    await wait(isCalm() ? 0 : 160);
    if (current !== run) return;
    const values = {
      n: formatCount(done),
      r: formatCount(remaining),
      da: doneWord(),
      ding: pluralOf(texts.ding[card.kind], done),
    };
    let text = !remaining
        ? fill(texts.ganz, values)
        : outcome.abgebrochen
          ? done
            ? fill(pluralOf(texts.abbruch, remaining), values)
            : texts.garabbruch
          : done
            ? fill(texts.teil, { ...values, nicht: wordFor('nicht', remaining) })
            : fill(texts.garnicht, {
                ...values,
                ding: pluralOf(texts.ding[card.kind], remaining),
                nicht: wordFor('nicht', remaining),
              }),
      details = '';
    if (remaining && !outcome.abgebrochen && reported === done) {
      const failed = card.running.filter(entry => !entry.isDone),
        names = failed.slice(0, 2).map(entry => shorten(entry.name ?? entry.befehl));
      details = [
        names.join(', '),
        failed.length > 2
          ? fill(pluralOf(texts.undweitere, failed.length - 2), {
              n: formatCount(failed.length - 2),
            })
          : '',
      ]
        .filter(Boolean)
        .join(' ');
    }
    showPill(
      remaining ? (outcome.abgebrochen ? 'halt' : 'fehl') : 'ok',
      text,
      details,
      !!outcome.rueckgaengig && done > 0,
    );
  }
  function showPill(iconName, text, details = '', withUndo = false) {
    const label = el('span', '', text);
    if (details) label.append(el('small', '', details));
    pill.replaceChildren(icon(iconName), label);
    pill.classList.toggle('sk-teil', iconName !== 'ok');
    if (withUndo) {
      const button = el('button', '', icon('zurueck'), el('span', '', texts.rueckgaengig));
      button.dataset.was = 'rueckgaengig';
      pill.append(button);
    }
    placePill();
    pill.offsetWidth;
    pill.parentNode.classList.remove('sk-sofort');
    pill.classList.add('sk-da');
    reportAreasSoon();
  }
  async function undo(ids) {
    // Only once the core says that they are back.
    if (!card || phase !== 'fertig' || !card.running) return;
    const current = ++run,
      entries = ids
        ? find(ids).filter(entry => card.running.includes(entry))
        : card.running.filter(entry => entry.isDone || entry.showsGone),
      missing = Math.max(0, (card.doneCount ?? entries.length) - entries.length);
    phase = 'zurueck';
    pill.classList.remove('sk-da');
    const sentence = count =>
      fill(pluralOf(texts.zurueck, count), { ding: pluralOf(texts.ding[card.kind], count) });
    if (card.kind === 'dateien' && !isCalm() && entries.length) {
      footer.replaceChildren();
      titleElement.textContent = sentence(entries.length);
      subtitleElement.textContent = '';
      card.shownCount = 0;
      countElement.textContent = '0';
      cardElement.classList.add('sk-ruhig');
      fit();
      placeCard();
      cardElement.classList.add('sk-da');
      await wait(120);
      if (current !== run) return;
      const batch = Math.max(1, Math.ceil(entries.length / 40)),
        flights = [],
        start = figurePlace();
      let arrived = 0;
      for (let i = 0; i < entries.length; i += batch) {
        if (current !== run) return;
        const part = entries.slice(i, i + batch),
          element = sheetOf(part[0]),
          land = () => {
            if (current !== run) return;
            showGone(part, false);
            arrived += part.length;
            countTo(arrived, 0);
          };
        if (element && card.inAir < MAX_IN_AIR)
          flights.push(
            fly([start.x, start.y + 6], positionOf(element), part[0].art, {
              backwards: true,
              duration: 480,
            }).then(land),
          );
        else land();
        await wait(24);
      }
      await Promise.all(flights);
      await wait(900);
      if (current !== run) return;
      cardElement.classList.remove('sk-da');
      await wait(160);
      if (current !== run) return;
    }
    phase = 'fertig';
    showPill(
      missing ? 'fehl' : 'ok',
      missing
        ? fill(texts.zurueckteil, { n: formatCount(entries.length), r: formatCount(missing) })
        : `${formatCount(entries.length)} ${sentence(entries.length)}`,
    );
    card.running = null;
    setTimeout(() => {
      if (current === run) hide();
    }, 3200);
  }
  async function decline() {
    // Whether it could still be stopped, the core says with finish({ abgebrochen: true }).
    if (phase === 'laeuft' || phase === 'beauftragt') {
      if (card.isStopping) return;
      card.isStopping = true;
      renderFooter();
      reportAreasSoon();
      report({ art: 'nein', id: card.id });
      return;
    }
    if (phase !== 'fragt' && phase !== 'gehoert') return;
    const current = ++run,
      id = card.id;
    phase = 'fertig';
    card.running = null;
    cardElement.classList.remove('sk-da');
    restoreFocus();
    clearAir();
    report({ art: 'nein', id });
    if (current !== run) return;
    await wait(isCalm() ? 0 : 160);
    if (current !== run) return;
    showPill('halt', texts.verworfen);
    await wait(1900);
    if (current === run) hide();
  }
  const restoreFocus = () => {
    if (cardElement.contains(document.activeElement)) {
      if (focusBefore?.isConnected && focusBefore !== document.body)
        focusBefore.focus({ preventScroll: true });
      else document.activeElement.blur();
    }
    focusBefore = null;
  };
  function clearAir() {
    airLayer?.replaceChildren();
    if (card) card.inAir = 0;
  }
  function reset() {
    clearAir();
    if (card) {
      card.openGroup = null;
    }
  }
  function hide() {
    if (!place) return;
    run++;
    countRun++;
    restoreFocus();
    phase = 'zu';
    cardElement.classList.remove('sk-da');
    pill.classList.remove('sk-da');
    clearAir();
    reportAreasSoon();
  }

  // Flights: only moving, scaling and opacity, at most 45 at a time.
  const sheetOf = entry =>
    (entry.sheet || (!card.isGrouped ? entry.ownSheet : null))?.element ||
    (card.isGrouped ? card.groups.find(group => group.entries.includes(entry))?.header : entry.row);
  function positionOf(element) {
    let position = card.positions.get(element);
    if (!position) {
      const box = element.getBoundingClientRect(),
        bodyBox = body.getBoundingClientRect();
      position = [
        box.left + box.width / 2,
        clamp(box.top + box.height / 2, bodyBox.top, bodyBox.bottom),
      ];
      card.positions.set(element, position);
    }
    return position;
  }
  function launch(kind, frames, timing) {
    const element = el('div', 'sk-flug', sheetIcon(kind, 1)),
      owner = card;
    airLayer.append(element);
    owner.inAir++;
    const animation = element.animate(frames, { fill: 'both', ...timing }),
      duration = timing.duration;
    // the timer covers a window that is hidden and draws nothing
    return Promise.race([animation.finished.catch(() => {}), wait(duration + 400)]).then(() => {
      if (element.isConnected) {
        element.remove();
        owner.inAir--;
      }
    });
  }
  function fly([fromX, fromY], [toX, toY], kind, { duration = 620, backwards = false } = {}) {
    // Along an arc. The way back is the same one in reverse.
    const [startX, startY, endX, endY] = backwards
        ? [toX, toY, fromX, fromY]
        : [fromX, fromY, toX, toY],
      controlX = startX + (endX - startX) * 0.45,
      controlY = Math.min(startY, endY) - 46 - Math.abs(endY - startY) * 0.25,
      spin = (Math.random() - 0.5) * 120,
      frames = Array.from({ length: 9 }, (_, i) => {
        const t = i / 8,
          rest = 1 - t;
        return {
          transform: `translate(${(rest * rest * startX + 2 * t * rest * controlX + t * t * endX).toFixed(1)}px,${(rest * rest * startY + 2 * t * rest * controlY + t * t * endY).toFixed(1)}px) translate(-50%,-50%) rotate(${(spin * t).toFixed(1)}deg) scale(${(1 - 0.74 * t ** 2.2).toFixed(3)})`,
          opacity: t < 0.97 ? 1 : 0,
        };
      });
    return launch(kind, frames, {
      duration,
      easing: 'cubic-bezier(.45,.05,.7,.6)',
      direction: backwards ? 'reverse' : 'normal',
    });
  }
  function flyIn(from, kind) {
    const current = run,
      figure = figurePlace();
    fly(from, [figure.x, figure.y + 6], kind).then(() => {
      if (current !== run) return;
      try {
        API.onSwallow?.(1 - card.shownCount / card.running.length);
      } catch (error) {
        console.error(error);
      }
      if (card.outcome && !card.inAir && !card.isPumping) conclude();
    });
  }
  function flyOut([x, y], kind) {
    const direction = side === 'rechts' ? 1 : -1;
    launch(
      kind,
      [
        { transform: `translate(${x}px,${y}px) translate(-50%,-50%)`, opacity: 1 },
        {
          transform: `translate(${x + direction * 26}px,${y - 34}px) translate(-50%,-50%) scale(1.25) rotate(${direction * 8}deg)`,
          opacity: 1,
          offset: 0.35,
        },
        {
          transform: `translate(${x + direction * 150}px,${y - 60}px) translate(-50%,-50%) rotate(${direction * 24}deg)`,
          opacity: 0,
        },
      ],
      { duration: 760, easing: 'cubic-bezier(.3,.1,.3,1)' },
    );
  }

  // Mouse and keyboard.
  function click(action) {
    // The same entry for the browser and for the core, which caught the click on a reported area.
    if (!card || phase === 'zu') return false;
    const [name, ...parts] = String(action).split(':'),
      target = parts.join(':');
    if (name === 'ja') {
      if (phase !== 'fragt' || !isReady() || card.clearing || !included().length) return false;
      const ids = included().map(entry => entry.id);
      setPhase('beauftragt');
      titleElement.textContent = texts.moment;
      reportAreasSoon();
      report({ art: 'ja', id: card.id, ids });
      return true;
    }
    if (name === 'nein') {
      if (phase !== 'fragt' || !isReady()) return false;
      decline();
      return true;
    }
    if (name === 'anhalten') {
      decline();
      return true;
    }
    if (name === 'gruppe') {
      const group = card.groups.find(item => String(item.id) === target);
      if (!group || !['fragt', 'gehoert'].includes(phase)) return false;
      toggleGroup(group);
      return true;
    }
    if (name === 'zeile') {
      const entry = card.all.find(item => String(item.id) === target);
      if (!entry) return false;
      if (card.openGroup) card.activeIndex = Math.max(0, card.openGroup.entries.indexOf(entry));
      toggleEntry(entry);
      return true;
    }
    if (name === 'weiter') {
      pageDown(target === 'liste' && card.openGroup ? card.openGroup.list : body);
      return true;
    }
    if (name === 'rueckgaengig') {
      const button = pill.querySelector('button');
      if (phase !== 'fertig' || !button || button.getAttribute('aria-disabled') === 'true')
        return false;
      button.setAttribute('aria-disabled', 'true');
      reportAreasSoon();
      report({ art: 'rueckgaengig', id: card.id });
      return true;
    }
    return false;
  }
  const focusables = () =>
    [...(phase === 'fertig' ? pill : cardElement).querySelectorAll('button,[tabindex="0"]')].filter(
      element =>
        element.tabIndex >= 0 &&
        element.offsetParent &&
        element.getAttribute('aria-disabled') !== 'true',
    );
  function onKey(key, backwards = false, isRepeat = false) {
    // Returns whether the card has used the key.
    if (!card || phase === 'zu' || phase === 'zurueck') return false;
    if (key === 'Escape' || key === 'Esc') {
      if (!['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(phase)) return false;
      decline();
      return true;
    }
    const active = document.activeElement,
      isInside = cardElement.contains(active) || pill.contains(active),
      focusable = focusables(),
      group = card.openGroup,
      openList = group?.list === active ? group : null;
    if (!isInside && key !== 'Tab') return false;
    const focus = element => {
      if (!element) return false;
      usesKeys = true;
      cardElement.classList.add('sk-tasten');
      pill.classList.add('sk-tasten');
      element.focus({ preventScroll: true });
      if (body.contains(element)) element.scrollIntoView({ block: 'nearest' });
      return true;
    };
    if (key === 'Tab') {
      if (!focusable.length || (!isInside && active && active !== document.body)) return false;
      const i = focusable.indexOf(active),
        j = i < 0 ? (backwards ? focusable.length - 1 : 0) : i + (backwards ? -1 : 1);
      return focus(focusable[(j + focusable.length) % focusable.length]);
    }
    if (openList) {
      const page = Math.max(1, Math.floor(openList.listHeight / ROW_HEIGHT) - 1),
        target = {
          ArrowDown: card.activeIndex + 1,
          ArrowUp: card.activeIndex - 1,
          PageDown: card.activeIndex + page,
          PageUp: card.activeIndex - page,
          Home: 0,
          End: openList.entries.length - 1,
        }[key];
      if (target !== undefined) {
        if (target < 0 && key === 'ArrowUp') return focus(openList.header);
        focus(openList.list);
        activate(openList, target);
        return true;
      }
      if ([' ', 'Enter', 'Delete'].includes(key)) {
        if (!isRepeat) toggleEntry(openList.entries[card.activeIndex]);
        return true;
      }
      if (key === 'ArrowLeft') {
        focus(openList.header);
        toggleGroup(openList, false);
        return true;
      }
      return false;
    }
    const headerOf = card.isGrouped ? card.groups.find(group => group.header === active) : null;
    if (headerOf) {
      if (key === 'ArrowRight') {
        if (card.openGroup !== headerOf) toggleGroup(headerOf, true);
        else focus(headerOf.list);
        return true;
      }
      if (key === 'ArrowLeft') {
        toggleGroup(headerOf, false);
        return true;
      }
      if (key === 'ArrowDown')
        return card.openGroup === headerOf
          ? focus(headerOf.list)
          : focus(card.groups[headerOf.index + 1]?.header) || true;
      if (key === 'ArrowUp') return focus(card.groups[headerOf.index - 1]?.header) || true;
    }
    if (key === 'ArrowDown' || key === 'ArrowUp') {
      if (active?.classList.contains('sk-x')) {
        const buttons = [...body.querySelectorAll('.sk-x')];
        return focus(buttons[buttons.indexOf(active) + (key === 'ArrowDown' ? 1 : -1)]) || true;
      }
      if (active === cardElement) {
        body.scrollBy({ top: key === 'ArrowDown' ? 60 : -60 });
        return true;
      }
      return false;
    }
    if (key === 'Enter' || key === ' ') {
      const action = active?.dataset?.was;
      if (!action) return false;
      if (!isRepeat) click(action);
      return true;
    }
    return false; // a key held down is not a yes
  }

  // All buttons that count right now, in page pixels (not screen pixels), clipped where a list
  // ends.
  function clickAreas() {
    if (!card || phase === 'zu' || phase === 'zurueck') return [];
    const areas = [],
      add = (element, ...clips) => {
        const box = element.getBoundingClientRect();
        let left = box.left,
          top = box.top,
          right = box.right,
          bottom = box.bottom;
        for (const clip of clips) {
          const clipBox = clip.getBoundingClientRect();
          left = Math.max(left, clipBox.left);
          right = Math.min(right, clipBox.right);
          top = Math.max(top, clipBox.top);
          bottom = Math.min(bottom, clipBox.bottom);
        }
        if (right - left >= 6 && bottom - top >= 6)
          areas.push({
            was: element.dataset.was,
            x: Math.round(left),
            y: Math.round(top),
            width: Math.round(right - left),
            height: Math.round(bottom - top),
          });
      };
    if (phase === 'fertig') {
      const button = pill.querySelector('button');
      if (
        button &&
        pill.classList.contains('sk-da') &&
        button.getAttribute('aria-disabled') !== 'true'
      )
        add(button);
      return areas;
    }
    for (const button of footer.querySelectorAll('[data-was]'))
      if (
        button.getAttribute('aria-disabled') !== 'true' &&
        (button.dataset.was === 'anhalten' || isReady())
      )
        add(button);
    if (!bodyMore.hidden) add(bodyMore);
    if (!['fragt', 'gehoert'].includes(phase)) return areas;
    if (card.openGroup) {
      if (!card.openGroup.more.hidden) add(card.openGroup.more, body);
      if (!card.clearing)
        for (const row of card.openGroup.list.querySelectorAll('.sk-z'))
          add(row, card.openGroup.list, body);
    }
    if (card.isGrouped) for (const group of card.groups) add(group.header, body);
    else if (!card.clearing)
      for (const row of body.querySelectorAll('.sk-z,:is(.sk-n,.sk-c) .sk-x')) add(row, body);
    return areas;
  }
  const timers = {};
  // Only if something has changed.
  function reportAreas() {
    const areas = clickAreas(),
      json = JSON.stringify(areas);
    if (json === lastAreas) return;
    lastAreas = json;
    report({ art: 'flaechen', id: card?.id ?? null, flaechen: areas });
  }
  // At once, and again when everything has arrived.
  function reportAreasSoon(delay = 280) {
    timers.soon ||= setTimeout(() => {
      timers.soon = 0;
      reportAreas();
    }, 0);
    clearTimeout(timers.settled);
    timers.settled = setTimeout(reportAreas, delay);
  }
  function pointAt(x, y) {
    if (!card) return '';
    const area = clickAreas().find(
        area => x >= area.x && x <= area.x + area.width && y >= area.y && y <= area.y + area.height,
      ),
      element =
        area &&
        [
          ...cardElement.querySelectorAll('[data-was]'),
          ...pill.querySelectorAll('[data-was]'),
        ].find(item => item.dataset.was === area.was);
    if (hovered !== element) {
      hovered?.classList.remove('sk-drauf');
      element?.classList.add('sk-drauf');
      hovered = element;
    }
    return area?.was || '';
  }
  function scroll(x, y, delta) {
    if (!card || !cardElement.classList.contains('sk-da')) return false;
    for (const scroller of [card.openGroup?.list, body]) {
      if (!scroller) continue;
      const box = scroller.getBoundingClientRect();
      if (
        x < box.left ||
        x > box.right ||
        y < box.top ||
        y > box.bottom ||
        scroller.scrollHeight - scroller.clientHeight <= 1
      )
        continue;
      const before = scroller.scrollTop;
      scroller.scrollTop += delta;
      if (scroller.scrollTop !== before) return true;
    }
    return false;
  }
  const state = () => ({
    phase,
    id: card?.id ?? null,
    ids: card ? (card.running || included()).map(entry => entry.id) : [],
    count: card?.shownCount ?? 0,
    inAir: card?.inAir ?? 0,
    isReady: phase === 'fragt' && isReady() && !card.clearing,
    density: card ? +cardElement.dataset.eng : 0,
  });

  Object.assign(API, {
    show,
    exclude,
    include,
    heard,
    setNote,
    start,
    progress,
    finish,
    undo,
    hide,
    moveFigure,
    clickAreas,
    click,
    pointAt,
    scroll,
    pressKey: (name, { shift = false, isRepeat = false } = {}) => onKey(name, shift, isRepeat),
    state,
    TEXTS,
  });
  window.SAMMELKARTE = API;
})();
