// The log, for experts and for troubleshooting. New lines are appended at the bottom without moving
// anyone who has scrolled up. Commands can be typed at the bottom, even while it is still loading.
// Copying is done by the app: a page loaded from disk has no access to the clipboard.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeButton } = app,
    MAX_LINES = 1000;
  app.views.protokoll = {
    title: 'seite.protokoll',
    backTo: 'einstellungen',
    build(container) {
      const filterChoice = value =>
        make(
          'label',
          {},
          make('input', {
            type: 'radio',
            name: 'pf',
            checked: value === 'alles',
            onchange: () => {
              this.onlyErrors = value === 'fehler';
              this.refresh('alles');
              this.list.scrollTop = this.list.scrollHeight;
            },
          }),
          make('span', {}, tr('protokoll.' + value)),
        );
      this.onlyErrors = false;
      this.query = '';
      this.search = make('input', {
        type: 'search',
        'aria-label': tr('suchen'),
        placeholder: tr('suchen'),
        autocomplete: 'off',
        spellcheck: 'false',
        oninput: () => {
          this.query = this.search.value.trim().toLowerCase();
          this.refresh('alles');
        },
      });
      this.input = make('input', {
        type: 'text',
        'aria-label': tr('protokoll.eingabe'),
        placeholder: tr('protokoll.eingabe'),
        autocomplete: 'off',
        spellcheck: 'false',
      });
      this.list = make('ol', {
        class: 'zeilen',
        tabindex: '0',
        'aria-label': tr('seite.protokoll'),
      });
      this.jumpButton = make(
        'button',
        {
          type: 'button',
          class: 'k schwebt',
          hidden: true,
          onclick: () => {
            this.list.scrollTop = this.list.scrollHeight;
          },
        },
        tr('protokoll.unten'),
      );
      this.list.addEventListener('scroll', () => {
        this.jumpButton.hidden = this.isAtEnd();
      });
      container.append(
        make(
          'div',
          { class: 'voll' },
          make('h1', { tabindex: '-1' }, tr('seite.protokoll')),
          make('p', { class: 'matt' }, tr('protokoll.s')),
          make(
            'div',
            { class: 'leiste' },
            make(
              'div',
              { class: 'segment', role: 'radiogroup', 'aria-label': tr('seite.protokoll') },
              filterChoice('alles'),
              filterChoice('fehler'),
            ),
            make('label', { class: 'suche' }, symbol('lupe'), this.search),
            make('span', { class: 'platz' }),
            makeButton(tr('protokoll.kopieren'), () =>
              send({ art: 'tu', was: 'kopieren', nur: this.onlyErrors ? 'fehler' : 'alles' }),
            ),
            makeButton(tr('protokoll.pruefen'), () => {
              send({ art: 'tu', was: 'pruefen' });
              app.notify(tr('protokoll.pruefen.s'));
            }),
            makeButton(tr('protokoll.bericht'), () => send({ art: 'tu', was: 'bericht' })),
            makeButton(tr('protokoll.ordner'), () => send({ art: 'tu', was: 'protokoll_ordner' })),
          ),
          make('div', { class: 'blatt' }, this.list, this.jumpButton),
          make(
            'form',
            {
              class: 'pille',
              onsubmit: event => {
                event.preventDefault();
                if (app.giveTask(this.input.value)) this.input.value = '';
              },
            },
            this.input,
            make('button', { class: 'rund voll', 'aria-label': tr('start.los') }, symbol('pfeil')),
          ),
        ),
      );
      this.refresh('alles');
      this.list.scrollTop = this.list.scrollHeight;
    },
    isAtEnd() {
      const list = this.list;
      return list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    },
    makeLine(line) {
      return make(
        'li',
        { class: line.klasse || 'normal' },
        make('time', {}, line.zeit || ''),
        make('span', {}, line.text),
      );
    },
    refresh(what, fresh) {
      if (what !== 'alles' && what !== 'protokoll') return;
      const wasAtEnd = this.isAtEnd(),
        matches = line =>
          (!this.onlyErrors || line.klasse === 'fehler') &&
          (!this.query || String(line.text).toLowerCase().includes(this.query));
      if (what === 'protokoll' && fresh) {
        this.list.querySelector('.leer')?.remove();
        this.list.append(...fresh.filter(matches).map(this.makeLine));
        while (this.list.children.length > MAX_LINES) this.list.firstChild.remove();
      } else this.list.replaceChildren(...state.log.filter(matches).map(this.makeLine));
      if (!this.list.children.length)
        this.list.append(
          make(
            'li',
            { class: 'leer' },
            tr(
              this.query
                ? 'protokoll.nichts'
                : this.onlyErrors
                  ? 'protokoll.keine_fehler'
                  : 'protokoll.leer',
            ),
          ),
        );
      if (wasAtEnd) this.list.scrollTop = this.list.scrollHeight;
    },
  };
  app.MAX_LOG_LINES = MAX_LINES;
})();
