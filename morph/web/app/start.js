// The start page: the figure, one sentence, an input and the most recent task. Behind it, the list
// of recent tasks.
(() => {
  const app = window.APP,
    {
      make,
      tr,
      state,
      symbol,
      send,
      makeButton,
      makeRoundButton,
      placeFigure,
      placeholders,
      quote,
    } = app;
  const BUSY = ['denkt', 'spricht'],
    RESULT_ICONS = { fertig: 'ok', angehalten: 'halt', fehler: 'fehl' };
  // The centre as [title, sentence, button]. The button only replaces the input while it is
  // working.
  function describeStatus() {
    const status = state.status,
      condition = status.zustand,
      words = placeholders(),
      mic = status.mikrofon || 'name';
    // claim nothing until the core has reported
    if (condition === 'laedt')
      return [tr('start.laedt'), status.mikrofon ? tr('start.laedt.s') : ''];
    if (condition === 'aus')
      return [
        tr('start.beendet'),
        status.grund || tr('start.beendet.s'),
        makeButton(tr('start.beendet.k'), () => send({ art: 'tu', was: 'einschalten' }), {
          kind: 'voll',
        }),
        status.datei
          ? make(
              'button',
              { type: 'button', class: 'wort', onclick: () => send({ art: 'tu', was: 'datei' }) },
              tr('start.beendet.datei', { datei: status.datei }),
            )
          : null,
      ];
    if (condition === 'hoert')
      return [tr('start.hoert'), state.heard ? quote(state.heard) : tr('start.hoert.s')];
    if (condition === 'karte')
      return [
        tr('start.karte'),
        status.tut || tr('start.karte.s'),
        makeButton(tr('anhalten'), stop, { kind: 'voll', icon: 'stopp' }),
      ];
    if (BUSY.includes(condition))
      return [
        status.tut || tr('start.' + condition),
        status.schritt || '',
        makeButton(tr('anhalten'), stop, { kind: 'voll', icon: 'stopp' }),
      ];
    if (condition === 'gestoppt')
      return [tr('start.gestoppt'), status.schritt || tr('start.gestoppt.s')];
    if (condition === 'fehler') return [tr('start.fehler'), status.grund || ''];
    if (condition !== 'ruht') return [tr('start.laedt'), ''];
    const mode = ['frei', 'taste', 'immer', 'aus', 'fehlt'].includes(mic) ? mic : 'name';
    if (mode === 'fehlt' && status.gesperrt)
      return [
        tr('p.gesperrt'),
        tr('start.gesperrt.s'),
        null,
        make(
          'button',
          {
            type: 'button',
            class: 'wort',
            onclick: () => send({ art: 'tu', was: 'erstprobe', tat: 'einstellung', wert: '' }),
          },
          tr('s.hallo.einstellung'),
        ),
      ];
    if (status.hinweis)
      return [
        tr('start.' + mode, words),
        status.hinweis,
        null,
        make(
          'button',
          { type: 'button', class: 'wort', onclick: () => send({ art: 'tu', was: 'datei' }) },
          tr('start.beendet.datei', { datei: status.datei }),
        ),
      ]; // a line in einstellungen.toml is invalid: it runs anyway, and this names the line
    return [
      tr('start.' + mode, words),
      tr(
        'start.' + mode + (mode === 'frei' && app.valueOf('ohr.frei_handeln') ? '.tut' : '') + '.s',
        words,
      ),
      null,
      mode === 'aus'
        ? make(
            'button',
            {
              type: 'button',
              class: 'wort',
              onclick: () =>
                send({
                  art: 'tu',
                  was: 'mikrofon',
                  auf: ['taste', 'frei'].includes(app.valueOf('ohr.hoert'))
                    ? app.valueOf('ohr.hoert')
                    : 'name',
                }),
            },
            tr('start.aus.k'),
          )
        : mode === 'fehlt'
          ? make(
              'button',
              {
                type: 'button',
                class: 'wort',
                onclick: () => app.show('einstellungen', 'zuhoeren'),
              },
              tr('start.fehlt.k'),
            )
          : null,
    ];
  }
  const stop = () => send({ art: 'tu', was: 'anhalten' });
  function micButton() {
    const mode = state.status.mikrofon,
      isOff = mode === 'aus' || mode === 'fehlt';
    return makeRoundButton(
      isOff ? 'mikaus' : 'mik',
      app.micText(mode),
      () =>
        mode === 'fehlt'
          ? app.show('einstellungen', 'zuhoeren')
          : send({ art: 'tu', was: 'mikrofon', auf: app.nextMicMode(mode) }),
      isOff ? 'zu' : mode === 'immer' ? 'dauernd' : '',
    );
  }
  app.views.start = {
    build(container) {
      const input = make('input', {
        type: 'text',
        'aria-label': tr('start.eingabe.l'),
        placeholder: tr('start.eingabe'),
        autocomplete: 'off',
        spellcheck: 'false',
        onblur: () =>
          setTimeout(() => {
            if (this.isHeldBack) this.refresh('lage');
          }, 120),
      });
      this.input = input;
      const form = make(
        'form',
        {
          class: 'pille',
          onsubmit: event => {
            event.preventDefault();
            if (app.giveTask(input.value)) input.value = '';
            else input.focus();
          },
        },
        make('span', { class: 'mikplatz' }),
        input,
        make('button', { class: 'rund voll', 'aria-label': tr('start.los') }, symbol('pfeil')),
      );
      this.heading = make('h1', { tabindex: '-1' });
      this.sentence = make('p');
      this.extra = make('div', { class: 'dazu' });
      this.action = make('div', { class: 'tat' });
      this.form = form;
      this.lastTask = make('div', { class: 'unten' });
      const sentence = this.sentence,
        heading = this.heading;
      new ResizeObserver(() =>
        sentence.classList.toggle('kurz', heading.offsetHeight > 50),
      ).observe(heading);
      container.append(
        make(
          'div',
          { class: 'mitte' },
          placeFigure(210),
          make(
            'div',
            { class: 'sagt' },
            make('div', { class: 'satz', 'aria-live': 'polite' }, this.heading, this.sentence),
            this.extra,
          ),
          this.action,
        ),
        this.lastTask,
      );
      this.refresh('alles');
    },
    // continue in the input after the language changed mid-sentence
    keepTyping() {
      this.action.replaceChildren(this.form);
      this.shown = 'feld';
      this.input.focus({ preventScroll: true });
      this.refresh('lage');
    },
    refresh(what) {
      if (['alles', 'lage', 'gehoert', 'einstellungen'].includes(what)) {
        const [title, text, button, extra] = describeStatus();
        this.heading
          .closest('.sagt')
          .classList.toggle(
            'grund',
            (state.status.zustand === 'aus' && !!state.status.grund) ||
              (state.status.zustand === 'ruht' && !!state.status.hinweis),
          );
        if (this.heading.textContent !== title) this.heading.textContent = title;
        if (this.sentence.textContent !== text) this.sentence.textContent = text;
        this.extra.replaceChildren(...(extra ? [extra] : []));
        // Never interrupt someone who is typing: the input stays until it is empty, with "stop" as
        // a text button above it.
        this.isHeldBack =
          !!button && document.activeElement === this.input && !!this.input.value.trim();
        if (this.isHeldBack)
          this.extra.replaceChildren(
            make(
              'button',
              {
                type: 'button',
                class: 'wort',
                onclick:
                  state.status.zustand === 'aus'
                    ? () => send({ art: 'tu', was: 'einschalten' })
                    : stop,
              },
              button.textContent,
            ),
          );
        const kind =
          button && !this.isHeldBack ? 'k:' + state.status.zustand + app.language() : 'feld';
        if (this.shown !== kind || what === 'alles') {
          const hadFocus = this.action.contains(document.activeElement);
          this.shown = kind;
          this.action.replaceChildren(button && !this.isHeldBack ? button : this.form);
          if (hadFocus)
            (kind === 'feld' ? this.input : this.heading).focus({ preventScroll: true });
        }
        const micState = state.status.mikrofon + app.language();
        if (this.shownMic !== micState || what === 'alles') {
          this.shownMic = micState;
          app.keepFocus(this.form, () => this.form.firstChild.replaceChildren(micButton()));
        }
      }
      if (what === 'alles' || what === 'zuletzt') {
        const entry = state.recent[0];
        this.lastTask.replaceChildren(
          entry
            ? make(
                'button',
                {
                  type: 'button',
                  class: 'letztes',
                  title: tr('zuletzt.alle'),
                  onclick: () => app.show('zuletzt'),
                },
                make(
                  'span',
                  { class: 'wie ' + (entry.wie || 'fertig') },
                  symbol(RESULT_ICONS[entry.wie] || 'ok'),
                ),
                make('span', { class: 'text' }, entry.text),
                make('time', {}, entry.wann),
                symbol('rechts'),
              )
            : '',
        );
      }
    },
  };
  app.views.zuletzt = {
    title: 'seite.zuletzt',
    backTo: 'start',
    build(container) {
      this.list = make('div', { class: 'spalte' });
      container.append(this.list);
      this.refresh('zuletzt');
    },
    refresh(what) {
      if (what !== 'zuletzt' && what !== 'alles') return;
      const snapshot = JSON.stringify(state.recent);
      if (what === 'zuletzt' && this.snapshot === snapshot && this.list.children.length) return;
      this.snapshot = snapshot;
      const children = [make('h1', { tabindex: '-1' }, tr('seite.zuletzt'))];
      let day = null;
      if (!state.recent.length) children.push(make('p', { class: 'matt' }, tr('zuletzt.leer')));
      for (const entry of state.recent) {
        const entryDay = entry.tag || 'heute';
        if (entryDay !== day) {
          day = entryDay;
          children.push(
            make(
              'h2',
              {},
              ['heute', 'gestern', 'frueher'].includes(entryDay) ? tr(entryDay) : entryDay,
            ),
            make('ul', { class: 'liste' }),
          );
        }
        children.at(-1).append(
          make(
            'li',
            {},
            make(
              'span',
              {
                class: 'wie ' + (entry.wie || 'fertig'),
                role: 'img',
                'aria-label': tr('wie.' + (RESULT_ICONS[entry.wie] ? entry.wie : 'fertig')),
              },
              symbol(RESULT_ICONS[entry.wie] || 'ok'),
            ),
            make(
              'div',
              { class: 'text' },
              make('b', {}, entry.text),
              entry.mehr && make('small', {}, entry.mehr),
            ),
            make('time', {}, entry.wann),
            entry.nochmal !== false &&
              makeRoundButton('nochmal', `${tr('nochmal')}: ${entry.text}`, () => {
                send({ art: 'tu', was: 'nochmal', nr: entry.nr });
                app.show('start');
              }),
          ),
        );
      }
      app.keepFocus(this.list, () => this.list.replaceChildren(...children));
    },
  };
})();
