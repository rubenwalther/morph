// The add-ons area of the app window. Exposes a single name: window.ADDONS.
// ADDONS.show(element, { liste, an, werte, sprache, laeuft, fehler }) builds the area
// ADDONS.update({ ... }) takes the same fields, only what changed: an: {id: true},
// werte: {id: {slider: number}}, laeuft: id or '', fehler: {id: true}, liste, sprache
// ADDONS.report = message => ... is the only callback: {art:'schalter', id, an},
// {art:'regler', id, regler, wert}, {art:'ansehen', id}, {art:'stopp', id}
// ADDONS.goBack() closes the open add-on and returns true if there was one (header arrow)
// The contents of addon.json are untrusted: they are only ever set through textContent. No markup
// from text, no storage, no network.
(() => {
  const TEXTS = {
    de: {
      titel: 'Add-ons',
      satz: 'Zusätze für ihn. Was aus ist, wird nicht geladen.',
      suchen: 'Add-ons suchen',
      leeren: 'Suche leeren',
      anzeigen: 'Anzeigen',
      alle: 'Alle',
      an: 'An',
      funktion: 'Funktionen',
      moment: 'Momente',
      'funktion.s': 'Damit kann er mehr.',
      'moment.s': 'Nur fürs Auge. Sie ändern nichts.',
      ansehen: 'Ansehen',
      stopp: 'Stopp',
      wieder: 'Wieder einschalten',
      laeuft: 'Läuft gerade auf dem Bildschirm.',
      stoppsagen: 'Läuft gerade auf dem Bildschirm. „Stopp“ sagen beendet es auch.',
      kaputt: 'Nach einem Fehler ausgeschaltet',
      'kaputt.s': 'Nach einem Fehler ausgeschaltet. Alles andere läuft weiter.',
      'bleibt.aus': 'Das ging nicht. Es bleibt aus.',
      'bleibt.an': 'Das ging nicht. Es bleibt an.',
      'bleibt.wert': 'Das ging nicht. Es bleibt beim alten Wert.',
      schalter: 'Eingeschaltet',
      erstan: 'Einstellen lässt es sich, sobald es an ist.',
      wann: 'Wann es kommt',
      oft: 'Wie oft',
      hoechstens: 'Höchstens {was}',
      leer: 'Es sind noch keine Add-ons da.',
      nichts: 'Dazu gibt es kein Add-on.',
      keinesan: 'Es ist keines eingeschaltet.',
      gefunden: '{n} gefunden',
      beendet: '{name}: beendet',
    },
    en: {
      titel: 'Add-ons',
      satz: 'Extras for it. What is off is not loaded.',
      suchen: 'Search add-ons',
      leeren: 'Clear search',
      anzeigen: 'Show',
      alle: 'All',
      an: 'On',
      funktion: 'Features',
      moment: 'Moments',
      'funktion.s': 'With these it can do more.',
      'moment.s': 'Just for the eye. They change nothing.',
      ansehen: 'Preview',
      stopp: 'Stop',
      wieder: 'Turn back on',
      laeuft: 'Running on the screen now.',
      stoppsagen: 'Running on the screen now. Saying “Stop” ends it too.',
      kaputt: 'Turned off after an error',
      'kaputt.s': 'Turned off after an error. Everything else keeps running.',
      'bleibt.aus': 'That did not work. It stays off.',
      'bleibt.an': 'That did not work. It stays on.',
      'bleibt.wert': 'That did not work. The old value stays.',
      schalter: 'Turned on',
      erstan: 'You can adjust it once it is on.',
      wann: 'When it appears',
      oft: 'How often',
      hoechstens: '{was} at most',
      leer: 'There are no add-ons yet.',
      nichts: 'There is no add-on for that.',
      keinesan: 'None is turned on.',
      gefunden: '{n} found',
      beendet: '{name}: ended',
    },
  };
  // The contract defines anlass and hoechstens (when it appears, how often at most) in German only.
  // Common values are translated here and {de, en} works too; anything else stays as it is and is
  // marked as German for screen readers.
  const ENGLISH_PHRASES = {
    'auf zuruf': 'when you ask',
    'jedes mal': 'every time',
    'einmal am tag': 'once a day',
    'einmal pro tag': 'once a day',
    'einmal in der woche': 'once a week',
    'einmal pro woche': 'once a week',
    'einmal im monat': 'once a month',
    'einmal je reflex': 'once per reflex',
    'einmal je ordner': 'once per folder',
    'einmal je auftrag': 'once per task',
    'einmal': 'once',
    'selten': 'rarely',
  };
  const ICONS = {
    lupe: 'M14.2 8.8a5.4 5.4 0 1 1-10.8 0 5.4 5.4 0 0 1 10.8 0M12.9 12.9l3.9 3.9',
    zu: 'm5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2',
    zurueck: 'M16 10H4M8.8 5.2 4 10l4.8 4.8',
    rechts: 'm7.6 4.8 5.2 5.2-5.2 5.2',
    '!spiel': 'M6.8 4.6v10.8L15.4 10z',
    '!stopp': 'M7 5h6a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  };
  const MANY = 12,
    NARROW_PX = 520,
    PATIENCE_MS = 4000,
    MAX_TEXT = 300,
    // search and filter appear from 13 add-ons on; how long to wait for an answer from the core
    SVG_NAMESPACE = 'http://www.w3.org/2000/svg';

  // -- Helpers
  function make(tag, props, ...children) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key.startsWith('on')) element.addEventListener(key.slice(2), value);
      else element.setAttribute(key, value === true ? '' : value);
    }
    element.append(...children.flat().filter(Boolean));
    return element;
  }
  function makeIcon(className, viewBox, path, isFilled) {
    const svg = document.createElementNS(SVG_NAMESPACE, 'svg'),
      line = document.createElementNS(SVG_NAMESPACE, 'path');
    svg.setAttribute('class', className);
    svg.setAttribute('viewBox', viewBox);
    svg.setAttribute('aria-hidden', 'true');
    line.setAttribute('d', path);
    if (isFilled) line.setAttribute('class', 'ao-fuell');
    svg.append(line);
    return svg;
  }
  const icon = name => makeIcon('ao-i', '0 0 20 20', ICONS[name], name[0] === '!');
  const setText = (element, text) => {
    if (element.textContent !== text) element.textContent = text;
  };
  const tr = (key, values = {}) =>
    TEXTS[language][key].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '');
  // Untrusted text: limited in length, without control characters or characters that change the
  // reading direction
  const cleanText = text =>
    (typeof text === 'string' || typeof text === 'number' ? String(text) : '')
      .slice(0, MAX_TEXT)
      .replace(
        /[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]+/g,
        ' ',
      )
      .trim();
  const inLanguage = (wording, wanted = language) =>
      cleanText(
        wording && typeof wording === 'object'
          ? wording[wanted] || wording.de || wording.en
          : wording,
      ),
    capitalize = text => text.replace(/^\p{Ll}/u, letter => letter.toUpperCase());
  const fold = text =>
      text
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, ''),
    asObject = value => (value && typeof value === 'object' && !Array.isArray(value) ? value : {});
  function describeTiming(wording, key) {
    // anlass and hoechstens in plain words: { text, isGermanOnly }
    let text = inLanguage(wording),
      isGermanOnly = false;
    if (!text) return null;
    if (language === 'en' && !(wording && typeof wording === 'object' && wording.en)) {
      const english = ENGLISH_PHRASES[text.toLowerCase().replace(/^höchstens /, '')];
      if (english) text = english;
      else isGermanOnly = true;
    }
    if (key === 'hoechstens' && /^(ein|zwei|drei|once|twice|\d)/i.test(text) && !isGermanOnly)
      text = tr('hoechstens', {
        was:
          language === 'en' ? text : text.replace(/^(Ein|Zwei|Drei)/, word => word.toLowerCase()),
      });
    return { text: capitalize(text), isGermanOnly };
  }
  let lastId = 0;
  const newId = () => 'ao' + ++lastId;

  // -- State. "confirmed" is what the core reported, "values" what the user sees, "pending" the
  // number of outstanding answers. Keys: 'fokus' for the switch, 'fokus/staerke' for a slider
  let language = 'de',
    addons = [],
    confirmed = {},
    values = {},
    pending = {},
    timers = {},
    running = '',
    failed = {},
    starting = '',
    notes = {};
  const isOn = id => values[id] === true,
    addonById = id => addons.find(addon => addon.id === id),
    stepOf = (addon, slider) => {
      const step = values[addon.id + '/' + slider.id];
      return Number.isInteger(step) && step >= 0 && step < slider.werte.length
        ? step
        : slider.standard;
    };
  const setTimer = (key, action, delay) => {
      clearTimeout(timers[key]);
      timers[key] = action && setTimeout(action, delay);
    },
    report = message => {
      if (typeof area.report === 'function') area.report(message);
    };
  function readAddons(list) {
    // only entries that follow the contract; one malformed entry must not affect the others
    const seen = new Set();
    return (Array.isArray(list) ? list : [])
      .filter(
        addon =>
          addon &&
          typeof addon === 'object' &&
          typeof addon.id === 'string' &&
          /^[a-z0-9-]{1,64}$/.test(addon.id) &&
          !seen.has(addon.id) &&
          seen.add(addon.id),
      )
      .map(addon => ({
        id: addon.id,
        name: addon.name,
        satz: addon.satz,
        art: addon.art === 'moment' ? 'moment' : 'funktion',
        anlass: addon.anlass,
        hoechstens: addon.hoechstens,
        bild:
          typeof addon.bild === 'string' &&
          (/^data:image\//.test(addon.bild) ||
            !/^\s*(\w[\w+.-]*:|\/\/)/.test(addon.bild) ||
            addon.bild.startsWith('file:'))
            ? addon.bild
            : '',
        regler: (Array.isArray(addon.regler) ? addon.regler : [])
          .filter(
            slider =>
              slider &&
              typeof slider.id === 'string' &&
              Array.isArray(slider.werte) &&
              slider.werte.length > 1,
          )
          .slice(0, 3)
          .map(slider => ({
            id: slider.id,
            name: slider.name,
            werte: slider.werte,
            standard:
              Number.isInteger(slider.standard) && slider.werte[slider.standard] !== undefined
                ? slider.standard
                : 0,
          })),
      }));
  }
  // A click applies immediately and is reported. If the core disagrees or does not answer within
  // four seconds, it is reverted with a note.
  function request(key, next, message) {
    if (values[key] === next) return;
    values[key] = next;
    pending[key] = (pending[key] || 0) + 1;
    showNote(message.id, '');
    setTimer(
      key,
      () => {
        pending[key] = 0;
        applyValue(key, confirmed[key]);
        redraw(message.id);
      },
      PATIENCE_MS,
    );
    redraw(message.id);
    report(message);
  }
  function applyValue(key, value) {
    const previous = values[key],
      id = key.split('/')[0];
    values[key] = value;
    if (timers[key] && !!previous !== !!value && key === id)
      showNote(id, value ? 'bleibt.an' : 'bleibt.aus');
    else if (timers[key] && key !== id && previous !== value) showNote(id, 'bleibt.wert');
    setTimer(key);
  }
  function confirm(key, value) {
    confirmed[key] = value;
    pending[key] = Math.max((pending[key] || 0) - 1, 0);
    if (!pending[key]) {
      if (values[key] === value || !timers[key]) {
        if (values[key] !== value) showNote(key.split('/')[0], '');
        values[key] = value;
        setTimer(key);
      } else applyValue(key, value);
    }
  }
  function showNote(id, key) {
    notes[id] = key;
    setTimer(
      '!' + id,
      key &&
        (() => {
          notes[id] = '';
          redraw(id);
        }),
      6000,
    );
    if (key) announce(tr(key));
  }

  function takeOver(message) {
    // validates everything from outside once; returns what needs to be redrawn
    message = asObject(message);
    let needsRebuild = false;
    const ids = new Set();
    if (message.sprache !== undefined) {
      const wanted = message.sprache === 'en' ? 'en' : 'de';
      needsRebuild ||= wanted !== language;
      language = wanted;
    }
    if (message.liste !== undefined) {
      addons = readAddons(message.liste);
      needsRebuild = true;
    }
    for (const [id, steps] of Object.entries(asObject(message.werte)))
      for (const [slider, step] of Object.entries(asObject(steps))) {
        confirm(id + '/' + slider, +step);
        ids.add(id);
      }
    // after an error the add-on is unloaded and off, as the contract says
    for (const [id, value] of Object.entries(asObject(message.fehler))) {
      failed[id] = !!value;
      ids.add(id);
      if (value) {
        if (!(id in asObject(message.an))) confirm(id, false);
        if (running === id && message.laeuft === undefined) running = '';
      }
    }
    for (const [id, value] of Object.entries(asObject(message.an))) {
      confirm(id, !!value);
      if (value && !asObject(message.fehler)[id]) failed[id] = false;
      ids.add(id);
    }
    if (message.laeuft !== undefined) {
      const previous = running;
      running = typeof message.laeuft === 'string' ? message.laeuft : '';
      for (const id of [previous, running, starting]) if (id) ids.add(id);
      starting = '';
      setTimer('!wartet');
      if (previous !== running) {
        const addon = addonById(running || previous);
        if (addon)
          announce(
            running
              ? inLanguage(addon.name) + ': ' + tr('laeuft')
              : tr('beendet', { name: inLanguage(addon.name) }),
          );
      }
    }
    for (const id of Object.keys(asObject(message.fehler)))
      if (failed[id]) {
        if (starting === id) starting = '';
        ids.add(id);
      }
    return { needsRebuild, ids };
  }

  // -- Building blocks
  let root = null,
    listPage = null,
    announcer = null,
    pictureObserver = null,
    sizeObserver = null,
    tiles = new Map(),
    detail = null,
    pointer = null,
    query = '',
    filter = 'alle',
    listScroll = 0;
  const announce = text => {
    if (announcer) {
      announcer.textContent = '';
      setTimeout(() => {
        if (announcer) announcer.textContent = text;
      }, 60);
    }
  };
  const redraw = id => {
    tiles.get(id)?.refresh();
    if (detail?.id === id) detail.refresh();
  };
  const scrollParent = () => {
    for (let element = root?.parentElement; element; element = element.parentElement)
      if (/auto|scroll/.test(getComputedStyle(element).overflowY)) return element;
    return null;
  };
  function makePicture(addon) {
    // loaded when the tile scrolls into view; without a picture the outline of the figure is shown
    const picture = make(
      'span',
      { class: 'ao-bild', 'aria-hidden': 'true' },
      makeIcon(
        'ao-leerbild',
        '0 0 64 48',
        'M8 38C8 20 17 8 32 8s24 12 24 30c0 3-2 4-5 4H13c-3 0-5-1-5-4M20 22c2-4 5-6 9-7',
      ),
    );
    if (!addon.bild) picture.classList.add('ao-fehlt');
    else
      picture.load = () => {
        const image = make('img', {
          alt: '',
          decoding: 'async',
          draggable: 'false',
          onload: () => picture.classList.add('ao-da'),
          onerror: () => {
            image.remove();
            picture.classList.add('ao-fehlt');
          },
        });
        image.src = addon.bild;
        picture.append(image);
      };
    return picture;
  }
  function makeSwitch(addon, label) {
    const checkbox = make('input', {
      type: 'checkbox',
      role: 'switch',
      class: 'ao-schalter',
      'aria-labelledby': label,
      onchange: () =>
        request(addon.id, checkbox.checked, {
          art: 'schalter',
          id: addon.id,
          an: checkbox.checked,
        }),
    });
    return checkbox;
  }
  // One button for three actions: preview, stop, turn back on. It stays in place and keeps the
  // focus. Clicks right after a change are ignored, because they were meant for the previous
  // action.
  function makeActionButton(addon) {
    const label = make('span', {}),
      button = make('button', {
        type: 'button',
        class: 'ao-tat',
        onclick: () => {
          if (performance.now() - changedAt < 350 || button.hasAttribute('aria-disabled')) return;
          if (shown === 'stopp') return report({ art: 'stopp', id: addon.id });
          if (shown === 'wieder')
            return request(addon.id, true, { art: 'schalter', id: addon.id, an: true });
          const previous = starting;
          starting = addon.id;
          if (previous) redraw(previous);
          setTimer(
            '!wartet',
            () => {
              starting = '';
              redraw(addon.id);
            },
            PATIENCE_MS,
          );
          redraw(addon.id);
          report({ art: 'ansehen', id: addon.id });
        },
      });
    let shown = '',
      changedAt = -1e4;
    const refresh = () => {
      const wanted =
        running === addon.id ? 'stopp' : failed[addon.id] && !isOn(addon.id) ? 'wieder' : 'ansehen';
      if (wanted !== shown) {
        if (shown) changedAt = performance.now();
        shown = wanted;
        button.classList.toggle('ao-ohne', wanted === 'wieder');
        setText(label, tr(wanted));
        button.replaceChildren(
          ...[wanted !== 'wieder' && icon(wanted === 'stopp' ? '!stopp' : '!spiel'), label].filter(
            Boolean,
          ),
        );
        button.setAttribute('aria-label', `${tr(wanted)}: ${inLanguage(addon.name) || addon.id}`);
      }
      button.toggleAttribute('aria-disabled', false);
      if (wanted === 'ansehen' && starting === addon.id)
        button.setAttribute('aria-disabled', 'true');
    };
    return { element: button, refresh };
  }
  const describeState = (addon, inDetail) =>
    running === addon.id
      ? [tr(inDetail ? 'stoppsagen' : 'laeuft'), 'ao-laeuft']
      : failed[addon.id] && !isOn(addon.id)
        ? [tr('kaputt.s'), 'ao-gesagt']
        : notes[addon.id]
          ? [tr(notes[addon.id]), 'ao-gesagt']
          : null;
  function makeTile(addon) {
    const id = newId(),
      name = make('button', {
        type: 'button',
        class: 'ao-name',
        id,
        'aria-describedby': id + 's',
        dir: 'auto',
        onclick: () => openDetail(addon.id),
      }),
      sentence = make('p', { class: 'ao-satz', id: id + 's', dir: 'auto' }),
      checkbox = makeSwitch(addon, id),
      button = makeActionButton(addon),
      element = make(
        'li',
        { class: 'ao-kachel' },
        makePicture(addon),
        make('div', { class: 'ao-text' }, make('h3', {}, name), sentence),
        button.element,
        checkbox,
      );
    setText(name, inLanguage(addon.name) || addon.id);
    const refresh = () => {
      const state = describeState(addon);
      checkbox.checked = isOn(addon.id);
      setText(sentence, state ? state[0] : inLanguage(addon.satz));
      sentence.className = 'ao-satz' + (state ? ' ' + state[1] : '');
      button.refresh();
    };
    refresh();
    return { element, name, refresh };
  }
  function makeSliderRow(addon, slider) {
    // short values side by side as everywhere in the app, long ones as a dropdown
    const labelId = newId(),
      labels = slider.werte.map(wording => inLanguage(wording)),
      title = make('b', { id: labelId });
    setText(title, inLanguage(slider.name) || slider.id);
    const choose = step =>
      request(addon.id + '/' + slider.id, step, {
        art: 'regler',
        id: addon.id,
        regler: slider.id,
        wert: step,
      });
    let field, refresh;
    if (labels.length > 4 || labels.join('').length > 30) {
      const select = make(
        'select',
        { 'aria-labelledby': labelId, onchange: () => choose(select.selectedIndex) },
        labels.map((wording, i) => {
          const option = make('option', { value: i });
          setText(option, wording);
          return option;
        }),
      );
      field = make('div', { class: 'ao-auswahl' }, select, icon('rechts'));
      refresh = () => {
        select.selectedIndex = stepOf(addon, slider);
      };
    } else {
      const options = labels.map((label, i) => {
        const text = make('span', {});
        setText(text, label);
        return make(
          'label',
          {},
          make('input', { type: 'radio', name: labelId, value: i, onchange: () => choose(i) }),
          text,
        );
      });
      field = make(
        'div',
        { class: 'ao-segment', role: 'radiogroup', 'aria-labelledby': labelId },
        options,
      );
      refresh = () =>
        options.forEach((option, i) => {
          option.firstChild.checked = i === stepOf(addon, slider);
        });
    }
    return {
      element: make('div', { class: 'ao-reihe' }, make('div', { class: 'ao-was' }, title), field),
      refresh,
    };
  }

  // -- The list
  const hasMany = () => addons.length > MANY,
    matches = (addon, words) => {
      const text = fold(
        [
          inLanguage(addon.name),
          inLanguage(addon.satz),
          inLanguage(addon.name, language === 'de' ? 'en' : 'de'),
          addon.id,
        ].join(' '),
      );
      return words.every(word => text.includes(word));
    };
  function groupAddons() {
    // Grouping only changes when the user searches, filters or opens the page, so nothing jumps
    // away when toggled.
    const words = fold(query).split(/\s+/).filter(Boolean);
    let list = hasMany()
      ? addons.filter(
          addon =>
            matches(addon, words) &&
            (filter === 'alle' || (filter === 'an' ? isOn(addon.id) : addon.art === filter)),
        )
      : addons;
    if (hasMany()) {
      const collator = new Intl.Collator(language === 'en' ? 'en' : 'de-CH');
      list = [...list].sort((addon, other) =>
        collator.compare(inLanguage(addon.name), inLanguage(other.name)),
      );
    }
    const broken = hasMany() ? list.filter(addon => failed[addon.id] && !isOn(addon.id)) : [],
      others = list.filter(addon => !broken.includes(addon));
    return [
      ['kaputt', broken],
      ['funktion', others.filter(addon => addon.art === 'funktion')],
      ['moment', others.filter(addon => addon.art === 'moment')],
    ].filter(group => group[1].length);
  }
  function fillList(container) {
    for (const [, tile] of tiles)
      pictureObserver?.unobserve(tile.element.querySelector('.ao-bild'));
    tiles = new Map();
    const groups = groupAddons(),
      count = groups.reduce((sum, group) => sum + group[1].length, 0);
    if (!count) {
      const note = make('p', {});
      setText(
        note,
        tr(!addons.length ? 'leer' : !query.trim() && filter === 'an' ? 'keinesan' : 'nichts'),
      );
      container.replaceChildren(
        make(
          'div',
          { class: 'ao-nichts' },
          note,
          query.trim() &&
            make(
              'button',
              {
                type: 'button',
                class: 'ao-wort',
                onclick: () => {
                  query = listPage.input.value = '';
                  listPage.applySearch();
                  listPage.input.focus();
                },
              },
              tr('leeren'),
            ),
        ),
      );
      return 0;
    }
    container.replaceChildren(
      ...groups.map(([kind, list]) => {
        const headingId = newId();
        return make(
          'section',
          { class: 'ao-gruppe', 'aria-labelledby': headingId },
          make('h2', { id: headingId }, tr(kind)),
          kind !== 'kaputt' && make('p', {}, tr(kind + '.s')),
          make(
            'ul',
            { class: 'ao-liste', role: 'list' },
            list.map(addon => {
              const tile = makeTile(addon);
              tiles.set(addon.id, tile);
              return tile.element;
            }),
          ),
        );
      }),
    );
    for (const [, tile] of tiles) {
      const picture = tile.element.querySelector('.ao-bild');
      if (picture.load) pictureObserver.observe(picture);
    }
    return count;
  }
  function buildList() {
    const container = make('div', {}),
      header = [
        make('h1', { tabindex: '-1' }, tr('titel')),
        make('p', { class: 'ao-unter' }, tr('satz')),
      ];
    listPage = make('div', { onkeydown: onArrowKey }, header);
    listPage.applySearch = () => {
      const count = fillList(container);
      listPage.clearButton && (listPage.clearButton.hidden = !query);
      if (query.trim()) announce(tr('gefunden', { n: count }));
    };
    if (hasMany()) {
      const groupName = newId(),
        input = (listPage.input = make('input', {
          type: 'search',
          'aria-label': tr('suchen'),
          placeholder: tr('suchen'),
          autocomplete: 'off',
          spellcheck: 'false',
          maxlength: '80',
          oninput: () => {
            query = input.value;
            listPage.applySearch();
            scrollToTop();
          },
          onkeydown: event => {
            if (event.key === 'Enter' || event.key === 'ArrowDown') {
              const tile = tiles.values().next().value;
              if (tile) {
                event.preventDefault();
                event.stopPropagation();
                tile.name.focus();
              }
            }
          },
        }));
      input.value = query;
      const scrollToTop = () => {
        const scroller = scrollParent();
        if (scroller && scroller.scrollTop > listPage.tools.offsetTop)
          scroller.scrollTop = listPage.tools.offsetTop;
      };
      listPage.clearButton = make(
        'button',
        {
          type: 'button',
          'aria-label': tr('leeren'),
          hidden: !query,
          onclick: () => {
            query = input.value = '';
            listPage.applySearch();
            input.focus();
          },
        },
        icon('zu'),
      );
      listPage.append(
        (listPage.tools = make(
          'div',
          { class: 'ao-werkzeug' },
          make('div', { class: 'ao-suche' }, icon('lupe'), input, listPage.clearButton),
          make(
            'div',
            { class: 'ao-segment', role: 'radiogroup', 'aria-label': tr('anzeigen') },
            ['alle', 'an', 'funktion', 'moment'].map(choice => {
              const radio = make('input', {
                type: 'radio',
                name: groupName,
                value: choice,
                onchange: () => {
                  filter = choice;
                  listPage.applySearch();
                  scrollToTop();
                },
              });
              radio.checked = choice === filter;
              return make('label', {}, radio, make('span', {}, tr(choice)));
            }),
          ),
        )),
      );
    } else {
      query = '';
      filter = 'alle';
    }
    listPage.append(container);
    fillList(container);
    return listPage;
  }
  function onArrowKey(event) {
    // The arrow keys move from tile to tile, staying on the same control: from switch to switch,
    // from "Preview" to "Preview".
    const direction = {
        ArrowDown: [0, 1],
        ArrowUp: [0, -1],
        ArrowRight: [1, 0],
        ArrowLeft: [-1, 0],
      }[event.key],
      tile = event.target.closest?.('.ao-kachel');
    if (!direction || !tile || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)
      return;
    const control = ['ao-name', 'ao-tat', 'ao-schalter'].find(className =>
      event.target.classList.contains(className),
    );
    if (!control) return;
    const box = tile.getBoundingClientRect(),
      x = box.left + box.width / 2,
      y = box.top + box.height / 2;
    let nearest = null,
      nearestCost = Infinity;
    for (const [, other] of tiles)
      if (other.element !== tile) {
        const target = other.element.getBoundingClientRect(),
          dx = target.left + target.width / 2 - x,
          dy = target.top + target.height / 2 - y,
          ahead = dx * direction[0] + dy * direction[1],
          aside = Math.abs(dx * direction[1]) + Math.abs(dy * direction[0]);
        if (ahead > 8 && (direction[1] || aside < 8) && ahead + aside * 2 < nearestCost) {
          nearestCost = ahead + aside * 2;
          nearest = other.element;
        }
      }
    event.preventDefault();
    if (nearest) {
      nearest.querySelector('.' + control).focus({ preventScroll: true });
      const scroller = scrollParent(),
        margin = (listPage.tools?.offsetHeight || 0) + 12;
      if (scroller) {
        const targetBox = nearest.getBoundingClientRect(),
          viewBox = scroller.getBoundingClientRect();
        if (targetBox.top < viewBox.top + margin)
          scroller.scrollTop -= viewBox.top + margin - targetBox.top;
        else if (targetBox.bottom > viewBox.bottom - 12)
          scroller.scrollTop += targetBox.bottom - viewBox.bottom + 12;
      }
    }
  }

  // -- A single add-on
  function buildDetail(addon) {
    const labelId = newId(),
      name = make('h1', { tabindex: '-1', dir: 'auto' }),
      sentence = make('p', { class: 'ao-unter', dir: 'auto' }),
      stateNote = make('p', { class: 'ao-lage', hidden: true }),
      button = makeActionButton(addon),
      checkbox = makeSwitch(addon, labelId),
      picture = makePicture(addon),
      hint = make('small', { id: labelId + 's' }, tr('erstan')),
      rows = addon.regler.map(slider => makeSliderRow(addon, slider));
    setText(name, inLanguage(addon.name) || addon.id);
    setText(sentence, inLanguage(addon.satz));
    checkbox.setAttribute('aria-describedby', labelId + 's');
    const timing = [
      ['wann', describeTiming(addon.anlass)],
      ['oft', describeTiming(addon.hoechstens, 'hoechstens')],
    ]
      .filter(entry => entry[1])
      .map(([key, info]) => {
        const definition = make('dd', { lang: info.isGermanOnly && 'de-CH', dir: 'auto' });
        setText(definition, info.text);
        return make('div', {}, make('dt', {}, tr(key)), definition);
      });
    const element = make(
      'div',
      { class: 'ao-einzeln' },
      make(
        'button',
        { type: 'button', class: 'ao-zurueck', onclick: () => closeDetail() },
        icon('zurueck'),
        tr('titel'),
      ),
      make('div', { class: 'ao-kopf' }, picture, make('div', {}, name, sentence, button.element)),
      stateNote,
      make(
        'div',
        { class: 'ao-karte' },
        make(
          'label',
          { class: 'ao-reihe' },
          make('span', { class: 'ao-was' }, make('b', { id: labelId }, tr('schalter')), hint),
          checkbox,
        ),
        rows.map(row => row.element),
      ),
      timing.length && make('dl', { class: 'ao-wann' }, timing),
    );
    const refresh = () => {
      const state = describeState(addon, true),
        on = isOn(addon.id);
      checkbox.checked = on;
      button.refresh();
      stateNote.hidden = !state;
      setText(stateNote, state ? state[0] : '');
      stateNote.className = 'ao-lage' + (state ? ' ' + state[1] : '');
      hint.hidden = on || !rows.length;
      for (const row of rows) {
        row.element.hidden = !on;
        row.refresh();
      }
    };
    refresh();
    if (picture.load) picture.load();
    return { id: addon.id, element, name, refresh };
  }
  function openDetail(id) {
    const addon = addonById(id);
    if (!addon) return;
    if (!detail) listScroll = scrollParent()?.scrollTop || 0;
    detail?.element.remove();
    detail = buildDetail(addon);
    listPage.hidden = true;
    root.classList.add('ao-offen');
    root.append(detail.element);
    const scroller = scrollParent();
    if (scroller) scroller.scrollTop = 0;
    detail.name.focus({ preventScroll: true });
  }
  function closeDetail() {
    if (!detail) return false;
    const id = detail.id;
    detail.element.remove();
    detail = null;
    listPage.hidden = false;
    root.classList.remove('ao-offen');
    updateLayout();
    const scroller = scrollParent();
    if (scroller) scroller.scrollTop = listScroll;
    (tiles.get(id)?.name || listPage.querySelector('h1')).focus({ preventScroll: true });
    return true;
  }
  // rows instead of tiles when there are many or space is tight
  function updateLayout() {
    const width = root?.parentElement?.clientWidth ? root.clientWidth : 0;
    if (width) root.classList.toggle('ao-zeilen', hasMany() || width < NARROW_PX);
  }
  function rebuild() {
    // Rebuilds everything: the first time, or when language or list change. An open add-on stays
    // open and the focus stays on the same control.
    const id = detail?.id,
      focused = document.activeElement,
      hadFocus = root.contains(focused),
      focusable = 'button,input,select,h1',
      position = hadFocus ? [...root.querySelectorAll(focusable)].indexOf(focused) : -1,
      scroller = scrollParent(),
      scroll = scroller?.scrollTop || 0;
    listPage?.remove();
    detail?.element.remove();
    detail = null;
    root.classList.remove('ao-offen');
    root.lang = language === 'en' ? 'en' : 'de-CH';
    pictureObserver?.disconnect();
    pictureObserver = new IntersectionObserver(
      entries => {
        for (const entry of entries)
          if (entry.isIntersecting) {
            pictureObserver.unobserve(entry.target);
            entry.target.load?.();
          }
      },
      { root: scroller, rootMargin: '80px 0px' },
    );
    root.classList.toggle('ao-zeilen', hasMany());
    root.prepend(buildList());
    updateLayout();
    if (id && addonById(id)) {
      const scroll = listScroll;
      openDetail(id);
      listScroll = scroll;
    }
    if (scroller) scroller.scrollTop = scroll;
    if (hadFocus) [...root.querySelectorAll(focusable)][position]?.focus({ preventScroll: true });
  }

  // -- Public interface
  const area = (window.ADDONS = {
    report: null,
    show(element, message) {
      for (const timer of Object.values(timers)) clearTimeout(timer);
      confirmed = {};
      values = {};
      pending = {};
      timers = {};
      failed = {};
      notes = {};
      running = starting = query = '';
      filter = 'alle';
      addons = [];
      listPage = detail = null;
      listScroll = 0;
      sizeObserver?.disconnect();
      announcer = make('div', { class: 'ao-nurohr', role: 'status' });
      root = make('div', { class: 'ao', onkeydown: onKey }, announcer);
      element.replaceChildren(root);
      takeOver(message);
      announcer.textContent = '';
      rebuild();
      sizeObserver = new ResizeObserver(updateLayout);
      sizeObserver.observe(element);
    },
    update(message) {
      const { needsRebuild, ids } = takeOver(message);
      if (!root) return;
      if (needsRebuild) rebuild();
      else for (const id of ids) redraw(id);
    },
    goBack: () => !!root?.isConnected && closeDetail(),
  });
  let justStopped = '';
  function onKey(event) {
    // Escape stops a running preview first, then clears the search, then returns to the list. After
    // that the key belongs to the window.
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    if (running && justStopped !== running) {
      justStopped = running;
      setTimeout(() => {
        justStopped = '';
      }, 2000);
      report({ art: 'stopp', id: running });
    } else if (event.target === listPage.input && query) {
      query = listPage.input.value = '';
      listPage.applySearch();
    } else if (!closeDetail()) return;
    event.preventDefault();
    event.stopPropagation();
  }
})();
