// Small building blocks shared by all pages of the app. Text is only ever set through textContent,
// never as markup: what the core sends may be untrusted.
(() => {
  const app = window.APP,
    { tr, symbol } = app;
  // make('button', { class: 'k', onclick: run }, 'Text', symbol('mik')): an element with properties
  // and children
  function make(tag, props, ...children) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === 'class') element.className = value;
      else if (key.startsWith('on')) element.addEventListener(key.slice(2), value);
      else if (key === 'stil')
        for (const [property, setting] of Object.entries(value))
          element.style.setProperty(property, setting);
      else if (key in element && typeof value !== 'string') element[key] = value;
      else element.setAttribute(key, value === true ? '' : value);
    }
    element.append(
      ...children.flat().filter(child => child !== undefined && child !== null && child !== false),
    );
    return element;
  }
  const clamp = (value, min, max) => Math.min(Math.max(value, min), max),
    reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Everything goes out as one console line, as on the stage: APP:{"art":...}. The core reads it in
  // javaScriptConsoleMessage.
  const send = message => {
    console.log('APP:' + JSON.stringify(message));
    if (typeof window.kern === 'function') window.kern(message);
  };

  // The current state. Only messages from the core change it. A setting shows its new value
  // immediately and reverts if the core rejects it.
  const state = {
    values: {},
    confirmed: {},
    pending: {},
    choices: {},
    locked: {},
    needRestart: [],
    status: { zustand: 'laedt' },
    recent: [],
    wishes: [],
    costs: {},
    log: [],
    screens: [],
    extra: [],
    talkKey: {},
    playingVoice: '',
    heard: '',
    setup: {},
    firstTry: {},
    reflexes: { an: false, liste: [] },
  };
  const valueOf = id => state.values[id],
    ownName = () => String(valueOf('name') || '').trim() || 'Morph';
  const talkKeyId = () => String(valueOf('tasten.sprechen') || 'rshift'),
    keyName = id => {
      id ||= talkKeyId();
      return app.hasText('taste.' + id) ? tr('taste.' + id) : id.toUpperCase();
    };
  const placeholders = () => ({ name: ownName(), taste: keyName() });

  const makeButton = (text, onClick, options = {}) =>
    make(
      'button',
      {
        type: 'button',
        class: 'k' + (options.kind ? ' ' + options.kind : ''),
        onclick: onClick,
        'aria-label': options.label,
        title: options.title,
        disabled: options.disabled,
      },
      options.icon && symbol(options.icon),
      text && make('span', {}, text),
    );
  const makeRoundButton = (icon, label, onClick, kind = '') =>
    make(
      'button',
      {
        type: 'button',
        class: 'rund ' + kind,
        'aria-label': label,
        title: label,
        onclick: onClick,
      },
      symbol(icon),
    );

  // -- The figure: the same blob as on the stage (morph.js), or Aurora (aurora.js) if selected.
  // There is only one in the app; it moves along from page to page. Without a GPU a static outline
  // takes its place.
  const BODY_STATES = {
      ruht: 'idle',
      hoert: 'listening',
      denkt: 'thinking',
      spricht: 'speaking',
      karte: 'confirm',
      gestoppt: 'stopped',
      fehler: 'error',
      aus: 'idle',
      laedt: 'idle',
    },
    TINTS = { laedt: 'grau', karte: 'gelb', fehler: 'rot', gestoppt: 'grau', aus: 'grau' };
  let body = null;
  function drawnOutline() {
    const outline = customElements.get('dirigent-blob')?.outlines?.idle || [],
      template = document.createElement('template');
    let path = `M${outline[0]},${outline[1]}`;
    for (let i = 2; i < outline.length; i += 6)
      path += `C${outline[i]},${outline[i + 1]} ${outline[i + 2]},${outline[i + 3]} ${outline[(i + 4) % outline.length]},${outline[(i + 5) % outline.length]}`;
    template.innerHTML = `<svg viewBox="0 0 128 128" aria-hidden="true"><defs><radialGradient id="glas" cx=".5" cy="1.02" r=".78"><stop stop-color="#3fe3cc"/><stop offset=".42" stop-color="#167d72"/><stop offset=".8" stop-color="#0d191b"/></radialGradient></defs><path d="${path}Z" fill="url(#glas)" stroke="rgba(120,225,208,.45)"/><path d="M42 49q7-7 17-9" fill="none" stroke="#dff" stroke-width="4.5" stroke-linecap="round" opacity=".85"/></svg>`;
    return template.content.firstChild;
  }
  // The real size of its slot comes from app.css (small window, narrower first start). Draw it at
  // exactly that size, otherwise it would cover the sentence below.
  const sizeObserver = new ResizeObserver(entries => {
    const place = body?.parentNode,
      width =
        entries.some(entry => entry.target === place) &&
        'state' in body &&
        parseFloat(getComputedStyle(place).width);
    if (width > 0) body.size = width;
  });
  const wantedBody = () =>
      valueOf('buehne.skin') === 'aurora' && customElements.get('dirigent-aurora')
        ? 'dirigent-aurora'
        : 'dirigent-morph',
    isOutdated = () =>
      !!body && ('state' in body ? body.localName !== wantedBody() : performance.now() >= retryAt);
  let retryAt = Infinity,
    // after the GPU dropped its surface: when to try again, with the delay doubling each time
    attempts = 0;
  function retryLater() {
    if (attempts > 9) return void (retryAt = Infinity);
    const ms = 300 * 2 ** attempts++;
    retryAt = performance.now() + ms;
    setTimeout(updateFigure, ms + 5);
  }
  function buildBody() {
    const tag = wantedBody(),
      next = customElements.get(tag) ? document.createElement(tag) : null,
      previous = body;
    if (previous?.dispose) previous.dispose();
    if (!next || !next.works) {
      if (attempts) retryLater();
      return void (body = drawnOutline());
    }
    next.isCalm = reducedMotion;
    body = next;
    retryAt = Infinity;
    const since = performance.now();
    next.prepare?.();
    next.addEventListener('weg', () => {
      const place = next.parentNode;
      next.dispose();
      if (body !== next) return;
      body = drawnOutline();
      place?.replaceChildren(body);
      if (performance.now() - since > 60000) attempts = 0;
      retryLater();
    });
  }
  function placeFigure(px) {
    if (!body || isOutdated()) buildBody();
    const place = make(
      'div',
      { class: 'figur', 'aria-hidden': 'true', stil: { '--gross': px + 'px' } },
      body,
    );
    if ('state' in body) body.size = px;
    sizeObserver.disconnect();
    sizeObserver.observe(place);
    updateFigure();
    return place;
  }
  // Coloured means listening. With the microphone off it turns grey, same as on the screen
  // (bedienung.js).
  function updateFigure(pose = state.pose || state.status.zustand) {
    if (!body) return;
    // the skin was just changed while the figure is visible
    if (isOutdated() && body.parentNode) {
      const place = body.parentNode;
      buildBody();
      place.replaceChildren(body);
      if ('state' in body) body.size = parseFloat(getComputedStyle(place).width) || 120;
    }
    const isDeaf =
      pose === 'ruht' && ['aus', 'fehlt'].includes(state.status.mikrofon) && !state.pose;
    if (!('state' in body))
      return void (body.dataset.farbe = isDeaf ? 'grau' : TINTS[pose] || 'mint');
    if ('look' in body) {
      body.look = valueOf('aurora.look');
      body.isDark = valueOf('buehne.aussehen') !== 'hell';
    }
    body.tint = isDeaf ? 'grau' : TINTS[pose] || 'mint';
    body.sign = pose === 'karte' ? 'frage' : '';
    body.state = BODY_STATES[pose] || 'idle';
    body.wake();
  }
  const setLevel = value => {
    if (body && 'state' in body) body.level = value;
    document.documentElement.style.setProperty('--pegel', clamp(+value || 0, 0, 1).toFixed(3));
  };

  // -- A short notice at the bottom: saved (with undo), or why something failed
  let noticeTimer = 0;
  function notify(text, action, kind) {
    const notice = document.getElementById('meldung');
    clearTimeout(noticeTimer);
    notice.replaceChildren(
      make('span', {}, text),
      ...(action
        ? [
            make(
              'button',
              {
                type: 'button',
                onclick: () => {
                  notice.classList.remove('da');
                  action.run();
                },
              },
              action.text,
            ),
          ]
        : []),
    );
    notice.classList.toggle('rot', kind === 'rot');
    notice.classList.add('da');
    const hide = () => {
      if (notice.contains(document.activeElement) || notice.matches(':hover'))
        noticeTimer = setTimeout(hide, 2000);
      else notice.classList.remove('da');
    };
    noticeTimer = setTimeout(hide, action || kind === 'rot' ? 6000 : 2200);
  }
  // Redraws without losing the focus: it ends up on the element at the same position.
  const FOCUSABLE = 'input,button,select,[tabindex]';
  function keepFocus(container, action) {
    const i = [...container.querySelectorAll(FOCUSABLE)].indexOf(document.activeElement);
    action();
    if (i >= 0 && !container.contains(document.activeElement))
      [...container.querySelectorAll(FOCUSABLE)][i]?.focus({ preventScroll: true });
  }
  // Leaving the page cancels whatever is waiting for a key press or a call.
  function cancelWaiting() {
    if (state.talkKey.wartet) {
      state.talkKey.wartet = false;
      send({ art: 'tu', was: 'taste_waehlen', an: false });
    }
    if (state.callTest?.wartet) send({ art: 'tu', was: 'rufprobe', an: false });
    state.callTest = null;
  }
  const quote = text => (app.language() === 'en' ? `“${text}”` : `«${text}»`);

  // Changing a setting: show it immediately, notify, offer undo. "values" is what the user sees,
  // "confirmed" what the core reported last, "pending" the number of outstanding answers. Only the
  // last answer counts; otherwise two quick clicks would make the display flicker, and a rejection
  // would restore the wrong value.
  function confirm(id, value) {
    if (value !== undefined) state.confirmed[id] = value;
    state.pending[id] = Math.max((state.pending[id] || 0) - 1, 0);
    if (!state.pending[id]) {
      if (id in state.confirmed) state.values[id] = state.confirmed[id];
      else delete state.values[id];
    }
  }
  function change(id, next, quietly) {
    const before = state.values[id];
    if (JSON.stringify(before) === JSON.stringify(next)) return;
    state.pending[id] = (state.pending[id] || 0) + 1;
    state.values[id] = next;
    app.refresh('einstellungen', [id]);
    send({ art: 'setze', id, wert: next });
    if (!quietly)
      notify(
        state.needRestart.includes(id) ? tr('neustart') : tr('gespeichert'),
        state.needRestart.includes(id)
          ? { text: tr('neu_starten'), run: () => send({ art: 'tu', was: 'neustart' }) }
          : { text: tr('rueckgaengig'), run: () => change(id, before, true) },
      );
  }
  // Clicking the microphone toggles it, as on the figure. Continuous listening can only be enabled
  // in the settings: switched on by accident, every sentence spoken in the room would become a
  // task.
  const nextMicMode = mode =>
      mode !== 'aus'
        ? 'aus'
        : ['taste', 'immer', 'frei'].includes(valueOf('ohr.hoert'))
          ? valueOf('ohr.hoert')
          : 'name',
    micText = mode =>
      tr(
        'f.' + (['name', 'frei', 'taste', 'immer', 'aus', 'fehlt'].includes(mode) ? mode : 'name'),
        placeholders(),
      );
  const giveTask = text => {
    const task = String(text || '').trim();
    if (task) send({ art: 'tu', was: 'auftrag', text: task });
    return !!task;
  };

  Object.assign(app, {
    make,
    clamp,
    reducedMotion,
    send,
    state,
    valueOf,
    ownName,
    keyName,
    talkKeyId,
    placeholders,
    makeButton,
    makeRoundButton,
    placeFigure,
    updateFigure,
    setLevel,
    notify,
    change,
    confirm,
    keepFocus,
    cancelWaiting,
    quote,
    nextMicMode,
    micText,
    giveTask,
    views: {},
  });
})();
