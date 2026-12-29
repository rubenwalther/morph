// The app window: receives messages from the core (window.nachricht), shows one view at a time and
// handles "back". Everything else lives in the views.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeRoundButton } = app,
    root = document.documentElement,
    stage = document.getElementById('ansicht'),
    header = document.getElementById('kopf');
  let view = null,
    page = '';
  // both pages of the first start; they handle their own steps
  const FIRST_START_PAGES = ['einrichten', 'erstprobe'];
  const textScale = () => app.clamp(+state.values['buehne.schrift'] || 1, 0.9, 1.4);
  // large text makes the layout switch to narrow earlier
  app.isWide = () => innerWidth / textScale() >= 720;
  // --frei: height available to the view, without the header
  function fitWindow() {
    const wide = app.isWide();
    root.dataset.breite = wide ? '' : 'schmal';
    root.style.setProperty('--frei', innerHeight / textScale() - 46 + 'px');
    return wide;
  }
  app.language = () => (state.values.sprache === 'en' ? 'en' : 'de');
  function applyWording() {
    // language, form of address and theme apply to the whole app immediately
    app.setWording(app.language(), state.values.anrede);
    root.lang = app.language() === 'en' ? 'en' : 'de-CH';
    root.dataset.tafel = state.values['buehne.aussehen'] === 'hell' ? 'hell' : 'dunkel';
    root.style.setProperty('--schrift', textScale());
    fitWindow();
    document.title = app.ownName();
  }
  // When the window resizes for the next page (message "masse"), that page would first be laid out
  // at the old size: one frame of the narrow list, then two columns. Show only the background until
  // the size is right.
  let targetSizes = null,
    waitTimer = 0;
  const hasSize = size =>
      !size || (Math.abs(size[0] - innerWidth) <= 2 && Math.abs(size[1] - innerHeight) <= 2),
    reveal = () => {
      clearTimeout(waitTimer);
      waitTimer = 0;
      document.body.classList.remove('gleich');
    },
    revealIfFits = () => {
      if (waitTimer && hasSize(targetSizes?.[page])) reveal();
    };
  // if no resize arrives, continue after 0.2 s anyway
  function waitForResize(previous) {
    reveal();
    if (hasSize(targetSizes?.[page]) || String(targetSizes[previous]) === String(targetSizes[page]))
      return;
    document.body.classList.add('gleich');
    waitTimer = setTimeout(reveal, 200);
  }
  // The page is kept in the URL so that a reload returns to it. Previews forbid that; the app must
  // not fail because of it.
  const HASH_PREFIX = location.hash.startsWith('#beispiel') ? 'beispiel/' : '';
  app.rememberPage = (page, target) => {
    try {
      history.replaceState(null, '', '#' + HASH_PREFIX + page + (target ? '/' + target : ''));
    } catch {
      /* not essential */
    }
  };
  app.updateHeader = () => {
    app.keepFocus(header, () => drawHeader());
  };
  const drawHeader = () => {
    const current = view,
      canGoBack = current && (current.goUp || current.backTo) && !current.isTopLevel?.(),
      isNarrowList = current?.frame?.classList.contains('nurliste');
    header.replaceChildren(
      ...[
        canGoBack && makeRoundButton('zurueck', tr('zurueck'), app.goBack),
        current?.title === 'seite.einstellungen' &&
          make('span', { class: 'ort' }, tr(current.title)),
        make('span', {
          class: 'platz',
          onmousedown: event => {
            if (event.button === 0 && root.dataset.leiste === 'eigen')
              send({ art: 'fenster', was: 'ziehen' });
          },
          ondblclick: () => {
            if (root.dataset.leiste === 'eigen') send({ art: 'fenster', was: 'gross' });
          },
        }),
        page === 'start' &&
          makeRoundButton('regler', tr('seite.einstellungen'), () => app.show('einstellungen')),
        root.dataset.leiste === 'eigen' &&
          make(
            'div',
            { class: 'fenster' },
            makeRoundButton('klein', tr('fenster.klein'), () =>
              send({ art: 'fenster', was: 'klein' }),
            ),
            makeRoundButton('gross', tr('fenster.gross'), () =>
              send({ art: 'fenster', was: 'gross' }),
            ),
            makeRoundButton(
              'weg',
              tr('fenster.zu'),
              () => send({ art: 'fenster', was: 'zu' }),
              'schliesst',
            ),
          ),
      ].filter(Boolean),
    );
    root.dataset.liste = isNarrowList ? 'ja' : '';
  };
  app.show = (next, target) => {
    if (!Object.hasOwn(app.views, next)) return;
    view?.close?.();
    const previous = page;
    page = next;
    view = app.views[next];
    root.dataset.seite = next;
    stage.replaceChildren();
    view.build(stage, target);
    app.updateHeader();
    app.rememberPage(next, target);
    if (previous) waitForResize(previous);
    send({ art: 'seite', seite: next, rubrik: target || '' });
    if (previous && !FIRST_START_PAGES.includes(next))
      stage.querySelector('h1')?.focus({ preventScroll: true });
  };
  app.goBack = () => {
    if (view?.goUp?.()) return app.updateHeader();
    if (view?.backTo) app.show(view.backTo);
  };
  app.refresh = (what, ids) => {
    if (
      what === 'einstellungen' &&
      (!ids || ids.some(id => ['buehne.skin', 'aurora.look', 'buehne.aussehen'].includes(id)))
    )
      app.updateFigure();
    if (
      what === 'einstellungen' &&
      (!ids ||
        ids.some(id =>
          ['sprache', 'anrede', 'buehne.aussehen', 'buehne.schrift', 'name'].includes(id),
        ))
    ) {
      const isReworded = app.language() + state.values.anrede !== app.appliedWording;
      app.appliedWording = app.language() + state.values.anrede;
      applyWording();
      if (isReworded && view) return rebuildView();
    }
    view?.refresh?.(what, ids);
  };
  function rebuildView() {
    const typed = page === 'start' ? view.input?.value : '';
    const wasTyping = page === 'start' && document.activeElement === view.input;
    app.keepFocus(document.body, () => redrawView());
    if (typed && page === 'start') {
      view.input.value = typed;
      if (wasTyping) view.keepTyping();
    }
  }
  function redrawView() {
    const target = page === 'einstellungen' ? view.openSection : '',
      scroll = document.querySelector('.inhalt')?.scrollTop || 0;
    if (FIRST_START_PAGES.includes(page)) {
      view.rebuild();
      return app.updateHeader();
    }
    view.close?.();
    stage.replaceChildren();
    view.build(stage, target);
    app.updateHeader();
    const content = document.querySelector('.inhalt');
    if (content) content.scrollTop = scroll;
  }

  // Validate incoming data once: a malformed entry must not break the whole page.
  const listOf = list =>
      Array.isArray(list) ? list.filter(item => item && typeof item === 'object') : [],
    mapOf = map => (map && typeof map === 'object' && !Array.isArray(map) ? map : {});
  const handlers = {
    ansicht: message => app.show(message.seite, message.rubrik),
    einstellungen: message => {
      if (message.ganz) {
        state.confirmed = {};
        state.values = {};
        state.pending = {};
        state.choices = {};
        state.locked = {};
      }
      for (const [id, value] of Object.entries(mapOf(message.werte))) app.confirm(id, value);
      for (const [id, options] of Object.entries(mapOf(message.wahl)))
        state.choices[id] = listOf(options).filter(item => 'wert' in item);
      Object.assign(state.locked, mapOf(message.gesperrt));
      if (Array.isArray(message.neustart)) state.needRestart = message.neustart;
      if (message.schirme)
        state.screens = listOf(message.schirme)
          .filter(
            screen =>
              ['x', 'y', 'b', 'h'].every(side => Number.isFinite(screen[side])) &&
              screen.b > 0 &&
              screen.h > 0,
          )
          .map(screen => ({ ...screen, wert: String(screen.wert) }));
      if (message.extra) {
        const extras = listOf(message.extra).filter(item => item.id && item.name),
          isNew = JSON.stringify(extras) !== JSON.stringify(state.extra);
        state.extra = extras;
        if (!isNew) delete message.extra;
      }
      app.refresh('einstellungen', Object.keys(mapOf(message.werte)));
      if (message.extra) app.refresh('extra');
    },
    abgelehnt: message => {
      if (message.id) {
        app.confirm(message.id);
        app.refresh('einstellungen', [message.id]);
      }
      app.notify(message.grund || tr('nicht_moeglich'), null, 'rot');
    },
    lage: message => {
      state.status = {
        mikrofon: state.status.mikrofon,
        zustand: state.status.zustand,
        ...(message.zustand ? {} : state.status),
        ...message,
      };
      if (message.zustand !== 'hoert' && page !== 'einrichten') state.heard = '';
      app.updateFigure();
      app.refresh('lage');
    },
    zuletzt: message => {
      state.recent = listOf(message.eintraege);
      app.refresh('zuletzt');
    },
    wuensche: message => {
      state.wishes = listOf(message.eintraege).filter(item => typeof item.text === 'string');
      app.refresh('wuensche');
    },
    kosten: message => {
      state.costs = { heute: +message.heute || 0, monat: +message.monat || 0 };
      app.refresh('kosten');
    },
    reflexe: message => {
      state.reflexes = {
        an: message.an === true,
        liste: listOf(message.liste).filter(reflex => reflex.id && reflex.titel),
      };
      app.refresh('reflexe');
    },
    pegel: message => app.setLevel(message.wert),
    gehoert: message => {
      state.heard = String(message.text || '');
      state.isFinal = !!message.fertig;
      app.refresh('gehoert');
    },
    gerufen: message => {
      state.callTest = { wartet: false, gehoert: !!message.gehoert };
      app.refresh('ruf');
    },
    taste: message => {
      state.talkKey = { ...state.talkKey, ...message };
      if (message.id) {
        state.confirmed['tasten.sprechen'] = state.values['tasten.sprechen'] = String(message.id);
        state.talkKey.wartet = false;
      }
      app.refresh(
        message.id ? 'einstellungen' : 'taste',
        message.id ? ['tasten.sprechen'] : undefined,
      );
    },
    stimme_spielt: message => {
      state.playingVoice = message.stimme || '';
      app.refresh('stimme');
    },
    protokoll: message => {
      const lines = listOf(message.zeilen);
      state.log = (message.neu ? state.log.concat(lines) : lines).slice(-app.MAX_LOG_LINES);
      app.refresh('protokoll', message.neu ? lines : null);
    },
    einrichten: message => {
      state.setup = { ...state.setup, ...message };
      if (page === 'einrichten') app.refresh('einrichten');
      else app.show('einrichten');
    },
    erstprobe: message => {
      state.firstTry = message;
      if (page === 'erstprobe') app.refresh('erstprobe');
      else if (message.schritt) app.show('erstprobe');
    },
    angehalten: message => {
      state.stopped = message.wie || 'knopf';
      app.refresh('angehalten');
    },
    addons: message => {
      state.addons = listOf(message.liste).filter(
        addon => typeof addon.id === 'string' && Array.isArray(addon.regler),
      );
      state.runningAddon = typeof message.laeuft === 'string' ? message.laeuft : '';
      app.refresh('addons');
    },
    meldung: message => app.notify(message.text, null, message.rot ? 'rot' : ''),
    fenster: message => {
      if (message.leiste) root.dataset.leiste = message.leiste;
      root.toggleAttribute('data-gross', !!message.gross);
      app.updateHeader();
    },
    // window size per page; without it the window keeps its size
    masse: message => {
      targetSizes = message.soll ? mapOf(message.soll) : null;
      revealIfFits();
    },
  };
  window.nachricht = message => {
    const handler = message && Object.hasOwn(handlers, message.art) && handlers[message.art];
    if (handler) handler(message);
    else console.warn('unbekannt', message && message.art);
  };
  app.MESSAGES = Object.keys(handlers);

  addEventListener('keydown', event => {
    if (event.key === 'Escape' && (state.talkKey.wartet || state.callTest?.wartet)) {
      app.cancelWaiting();
      app.refresh('ruf');
      return app.refresh('taste');
    }
    if (event.key === 'Escape' && !event.defaultPrevented) {
      const field = document.activeElement;
      if (field?.matches?.('input[type=search]') && field.value) {
        field.value = '';
        field.dispatchEvent(new Event('input'));
      } else if (!FIRST_START_PAGES.includes(page) && page !== 'start') app.goBack();
    }
    if (
      event.key === 'f' &&
      (event.ctrlKey || event.metaKey) &&
      ['einstellungen', 'protokoll'].includes(page)
    ) {
      event.preventDefault();
      (view.search || view.input).focus();
    }
  });
  let wasWide = app.isWide();
  addEventListener('resize', () => {
    const wide = fitWindow();
    revealIfFits();
    if (wide !== wasWide) {
      wasWide = wide;
      if (page === 'einstellungen') {
        if (wide && view.frame.classList.contains('nurliste'))
          view.openPart(view.openSection || 'name');
        app.updateHeader();
      }
    }
  });
  for (const [id, value] of Object.entries(window.VON_ANFANG || {})) app.confirm(id, value);
  applyWording();
  app.appliedWording = app.language() + state.values.anrede;
  const [firstPage, target] = (
    location.hash.slice(1).replace(/^beispiel\/?/, '') ||
    new URLSearchParams(location.search).get('seite') ||
    ''
  ).split('/');
  app.show(Object.hasOwn(app.views, firstPage) ? firstPage : 'start', target);
  window.bereit = true;
  send({ art: 'bereit' });
})();
