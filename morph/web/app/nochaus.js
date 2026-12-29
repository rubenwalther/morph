// The "Experiments" page: everything it can do that is still off, each with a description, how well
// tested it is, what it requires and an example. Same entries in the same order as nochaus.DINGE
// (tests/test_nochaus.py). What was already on when the page opened is listed below as a plain row;
// a card that was just turned on stays until the page is opened again.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, makeButton, valueOf, change } = app;
  // tested: 0 never, 1 barely, 2 several times on Windows. trial: tun (the example is sent as a
  // task), feld (a name is missing, so it goes into the input on the start page), sagen (only
  // noticeable in conversation)
  const GROUPS = [
    {
      group: 'allein',
      items: [
        { id: 'versuche.reflexe', icon: 'blitz', tested: 2, trial: 'tun' },
        { id: 'versuche.ablaeufe', icon: 'ablauf', tested: 1, trial: 'tun' },
        { id: 'versuche.von_selbst', icon: 'voraus', tested: 0, trial: 'tun' },
        { id: 'dauer.immer', icon: 'dran', tested: 1, trial: 'tun', needs: 'mehr' },
      ],
    },
    {
      group: 'reden',
      items: [
        {
          id: 'ohr.hoert',
          icon: 'frei',
          tested: 0,
          trial: 'sagen',
          onValue: 'frei',
          offValue: 'name',
        },
        { id: 'versuche.frueh', icon: 'frueh', tested: 0, trial: 'sagen', needs: 'karte' },
        { id: 'versuche.gespraech', icon: 'gespraech', tested: 1, trial: 'tun' },
        { id: 'versuche.vorschlagen', icon: 'vorschlag', tested: 0, trial: 'sagen' },
      ],
    },
    {
      group: 'erklaeren',
      items: [
        { id: 'lernen.papier', icon: 'papier', tested: 1, trial: 'tun' },
        { id: 'lernen.nachlesen', icon: 'buch', tested: 1, trial: 'tun' },
        {
          id: 'versuche.austausch',
          icon: 'bauen',
          tested: 1,
          trial: 'tun',
          extras: [['versuche.erklaeren', 'schalter']],
        },
        { id: 'buehne.tafel_ordnet', icon: 'tafel', tested: 0, trial: 'tun' },
      ],
    },
    {
      group: 'verbinden',
      items: [
        {
          id: 'schwarm.an',
          icon: 'helfer',
          tested: 2,
          trial: 'tun',
          needs: 'mehr',
          extras: [
            ['schwarm.max_helfer', 'zahl', { steps: [1, 2, 3, 4, 5, 6, 7, 8], text: String }],
          ],
        },
        { id: 'versuche.anrufe', icon: 'anruf', tested: 1, trial: 'feld', needs: 'programm' },
        { id: 'versuche.chat', icon: 'kette', tested: 0, trial: 'tun', needs: 'abo' },
        { id: 'verbinden.an', icon: 'hinein', tested: 0, trial: 'sagen', needs: 'code' },
        { id: 'addons.an', icon: 'addons', tested: 1, trial: 'tun' },
      ],
    },
  ];
  const EXPERIMENTS = GROUPS.flatMap(group => group.items),
    experimentText = (item, part) => tr(`x.${item.id}.${part}`, app.placeholders()),
    titleOf = item => tr(app.hasText('x.' + item.id) ? 'x.' + item.id : 'e.' + item.id);
  const isOn = item =>
      item.onValue ? valueOf(item.id) === item.onValue : valueOf(item.id) === true,
    turn = (item, on) => change(item.id, item.onValue ? (on ? item.onValue : item.offValue) : on);
  // while it is not running, things can be turned on but not tried out
  const isNotRunning = () => state.status.zustand === 'aus';

  function tryOut(item, hint) {
    if (!isOn(item)) turn(item, true);
    if (item.trial === 'sagen') {
      hint.hidden = false;
      return;
    }
    if (item.trial === 'tun') app.giveTask(experimentText(item, 'probe'));
    app.show('start');
    const input = app.views.start.input;
    if (item.trial === 'feld' && input) {
      input.value = experimentText(item, 'probe');
      input.focus();
    }
  }
  function makeCard(item) {
    const labelId = 'x-' + item.id,
      hint = make(
        'p',
        { class: 'xhin', role: 'status', hidden: true },
        item.trial === 'sagen' ? experimentText(item, 'probe') : '',
      ),
      turnButton = makeButton(tr('x.ein'), () => turn(item, !isOn(item)), {
        label: `${tr('x.ein')}: ${titleOf(item)}`,
      }),
      tryButton = makeButton(tr('x.probieren'), () => tryOut(item, hint), {
        kind: 'still',
        icon: 'spiel',
        label: `${tr('x.probieren')}: ${titleOf(item)}`,
      }),
      reason = make('p', { class: 'xwarum', hidden: true });
    const element = make(
      'article',
      { class: 'xkarte', 'aria-labelledby': labelId, 'data-x': item.id },
      make(
        'div',
        { class: 'xkopf' },
        make('span', { class: 'xbild' }, symbol(item.icon)),
        make('h3', { id: labelId }, titleOf(item)),
      ),
      make('p', { class: 'xsatz' }, experimentText(item, 's')),
      make(
        'ul',
        { class: 'xwie' },
        make(
          'li',
          {},
          make(
            'span',
            { class: 'xpunkte', 'aria-hidden': 'true' },
            [0, 1, 2].map(i => make('i', { class: i < item.tested ? 'gab' : '' })),
          ),
          experimentText(item, 'lief'),
        ),
        item.needs &&
          make(
            'li',
            { class: 'xbraucht' },
            make('span', { class: 'xpunkte', 'aria-hidden': 'true' }, symbol('plus')),
            tr('x.braucht.' + item.needs),
          ),
      ),
      item.trial === 'sagen' ? hint : make('q', { class: 'xprobe' }, experimentText(item, 'probe')),
      reason,
      make('div', { class: 'xtat' }, turnButton, tryButton),
    );
    return {
      element,
      refresh: () => {
        const on = isOn(item),
          lockReason = state.locked[item.id],
          isKnown = item.id in state.values;
        element.classList.toggle('an', on);
        turnButton.lastChild.textContent = tr(on ? 'x.aus' : 'x.ein');
        turnButton.setAttribute('aria-label', `${tr(on ? 'x.aus' : 'x.ein')}: ${titleOf(item)}`);
        turnButton.disabled = !isKnown || (!!lockReason && !on);
        tryButton.disabled = !isKnown || !!lockReason || isNotRunning();
        reason.hidden = !lockReason;
        const needs = element.querySelector('.xbraucht');
        if (needs) needs.hidden = !!lockReason;
        reason.textContent = lockReason || '';
      },
    };
  }
  function makeRow(item) {
    // already on: the switch and its related settings
    const labelId = 'x-' + item.id,
      checkbox = make('input', {
        type: 'checkbox',
        role: 'switch',
        class: 'schalter',
        'aria-labelledby': labelId,
        onchange: () => turn(item, checkbox.checked),
      }),
      extras = (item.extras || []).map(([settingId, kind, options]) =>
        app.controls[kind](settingId, options || {}),
      );
    extras.forEach(control => control.element.classList.add('unter'));
    return {
      element: [
        make(
          'label',
          { class: 'reihe', 'data-x': item.id },
          make('span', { class: 'xbild' }, symbol(item.icon)),
          make(
            'span',
            { class: 'was' },
            make('b', { id: labelId }, titleOf(item)),
            make('small', {}, experimentText(item, 's')),
          ),
          checkbox,
        ),
        ...extras.map(control => control.element),
      ],
      refresh: () => {
        checkbox.checked = isOn(item);
        for (const control of extras) {
          control.element.hidden = !isOn(item);
          control.refresh();
        }
      },
    };
  }
  app.controls.nochaus = () => {
    const element = make('div', { class: 'nochaus' });
    let parts = [],
      shown = '';
    function build() {
      const turnedOn = EXPERIMENTS.filter(item => item.id !== 'ohr.hoert' && isOn(item)),
        isMissing = item =>
          !isOn(item) && !(item.id === 'ohr.hoert' && valueOf(item.id) === 'immer');
      parts = []; // free or continuous listening is changed under "Listening"
      const groups =
        EXPERIMENTS.filter(isMissing).length < 6
          ? [{ group: '', items: EXPERIMENTS.filter(isMissing) }].filter(
              group => group.items.length,
            )
          : // a handful of entries needs no groups
            GROUPS.map(group => ({ ...group, items: group.items.filter(isMissing) })).filter(
              group => group.items.length,
            );
      const add = part => {
        parts.push(part);
        return part.element;
      };
      element.replaceChildren(
        ...[
          valueOf('gehirn.weg') === 'lokal' && make('p', { class: 'xlokal' }, tr('x.lokal')),
          ...groups.flatMap(group => [
            make('h2', {}, tr(group.group ? 'x.g.' + group.group : 'x.noch_aus')),
            make(
              'div',
              { class: 'xliste' },
              group.items.map(item => add(makeCard(item))),
            ),
          ]),
          !groups.length && make('p', { class: 'xlokal' }, tr('x.alles_an')),
          turnedOn.length && make('h2', {}, tr('x.schon_an')),
          turnedOn.length &&
            make(
              'div',
              { class: 'karte' },
              turnedOn.flatMap(item => add(makeRow(item))),
            ),
        ].filter(Boolean),
      );
    }
    return {
      element,
      refresh: what => {
        const snapshot = JSON.stringify([
          app.language(),
          valueOf('anrede'),
          valueOf('gehirn.weg') === 'lokal',
          EXPERIMENTS.some(item => item.id in state.values),
        ]);
        // only rebuild when the texts change or the first state arrives
        if (snapshot !== shown) {
          shown = snapshot;
          app.keepFocus(element, build);
        }
        parts.forEach(part => part.refresh(what));
      },
    };
  };
  app.experimentSearchTexts = () =>
    EXPERIMENTS.map(item => ({
      id: item.id,
      name: titleOf(item),
      text: [titleOf(item), experimentText(item, 's'), experimentText(item, 'probe')].join(' '),
    }));
})();
