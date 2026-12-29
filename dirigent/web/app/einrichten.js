// The first start. The conversation is in charge (introduction.py); this page shows its current
// step and decides nothing itself. Everything it displays comes with the message "einrichten"
// (kennenlernen.bild): schritt, stand, phase, wahl ... Every click goes out as { art: 'tu', was:
// 'einrichten', tat, wert, feld, gang } and has the same effect as saying it. "gang" is the
// revision of the state and is sent back with every click: if the voice was faster, the click is
// ignored and the page receives the new state.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeButton, placeFigure, keyName } = app;
  const EMPTY = {
    schritt: '',
    schritte: [],
    rest: 0,
    erster: true,
    phase: '',
    stand: 'wartet',
    grund: '',
    satz: '',
    gehoert: '',
    taste: false,
    hoert: true,
    haltung: 'ruht',
    wahl: [],
    wert: '',
    wie: '',
    mehr: '',
    bilder: '',
    wieder: false,
  };
  const readStatus = () => {
    const status = { ...EMPTY, ...state.setup };
    if (!Array.isArray(status.wahl)) status.wahl = [];
    return status;
  };
  const click = (action, value = '') => {
    const field = app.views.einrichten.step?.field;
    send({
      art: 'tu',
      was: 'einrichten',
      tat: action,
      wert: value,
      feld: field && !field.closest('[hidden]') ? field.value : '',
      gang: state.setup.gang || 0,
    });
  };
  const textButton = (label, onClick) =>
      make('button', { type: 'button', class: 'wort', onclick: onClick }, label),
    rebuildIfChanged = (place, snapshot, ...children) => {
      const key = JSON.stringify(snapshot) + app.appliedWording;
      if (place.stand !== key) {
        place.stand = key;
        app.keepFocus(place, () =>
          place.replaceChildren(
            ...children
              .flat()
              .flatMap(child => (typeof child === 'function' ? child() : child))
              .filter(Boolean),
          ),
        );
      }
    };
  const callName = status => status.wert || app.ownName(),
    checkMark = icon => make('span', { class: 'kreis' }, symbol(icon || 'haken'));

  // A piece of the keyboard to help find the key: drawn for the right Shift key, just the name for
  // any other.
  function drawKeyboard() {
    const keyCap = (label, width, isTarget) =>
      make('kbd', { class: isTarget ? 'hier' : '', stil: { '--b': width + 'px' } }, label);
    if (app.talkKeyId() !== 'rshift')
      return make(
        'div',
        { class: 'tastatur' },
        make(
          'div',
          {},
          keyCap(
            keyName()
              .replace(/^(die|the) /, '')
              .replace(/^./, letter => letter.toUpperCase()),
            210,
            true,
          ),
        ),
      );
    const [upper, lower] = app.language() === 'en' ? ["L;'", ',./'] : ['LÖÄ', ',.-'],
      keyRow = letters => [...letters].map(letter => keyCap(letter, 46));
    return make(
      'div',
      { class: 'tastatur', role: 'img', 'aria-label': keyName() },
      make('div', {}, ...keyRow(upper), keyCap(tr('s.hallo.enter'), 94)),
      make('div', {}, ...keyRow(lower), keyCap(tr('s.hallo.umschalt'), 150, true)),
    );
  }
  app.drawKeyboard = drawKeyboard; // also used by the three steps before this one (erstprobe.js)
  let isMetering = false;
  const setMetering = on => {
    if (on !== isMetering) {
      isMetering = on;
      send({ art: 'tu', was: 'pegel', an: on });
    }
  };

  // the key works but no speech is recognized: show the microphone instead
  const SILENT_REASONS = ['stumm', 'undeutlich'];

  // Per step: title(status), sentence(status) below it (replaced by what it says, if anything),
  // build() -> elements, refresh(status), canGoOn(status): whether "Next" is available or something
  // is left to do
  const STEPS = {
    hallo: {
      title: status =>
        status.stand === 'gut'
          ? tr('s.hallo.da')
          : status.phase === 'taste'
            ? tr('s.hallo.waehle')
            : !status.hoert
              ? tr('s.hallo.taub')
              : status.taste
                ? tr('s.hallo.hoert')
                : SILENT_REASONS.includes(status.grund)
                  ? tr('s.hallo.stumm')
                  : tr(status.wieder ? 's.hallo.jetzt' : 's.hallo'),
      sentence: status =>
        status.stand === 'gut'
          ? tr('s.hallo.da.s')
          : status.grund === 'laedt'
            ? tr('s.hallo.laedt')
            : '',
      canGoOn: status => status.stand === 'gut' || !status.hoert,
      build() {
        this.keyboard = make('div');
        this.heardText = make('p', { class: 'gehoert', 'aria-live': 'polite' });
        this.micControl = null;
        this.help = make('div', { class: 'stapel' });
        this.extras = make('div', { class: 'nebenbei' });
        return [this.keyboard, this.heardText, this.help, this.extras];
      },
      refresh(status, what) {
        const isChoosing = status.phase === 'taste',
          isDone = status.stand === 'gut',
          isSilent = SILENT_REASONS.includes(status.grund) && !isDone && !isChoosing,
          isBlocked = status.grund === 'gesperrt';
        rebuildIfChanged(
          this.keyboard,
          [app.talkKeyId(), isChoosing, isSilent],
          isChoosing || isSilent ? null : drawKeyboard,
        );
        this.keyboard.firstChild?.classList.toggle('gedrueckt', !!status.taste);
        this.heardText.textContent = status.gehoert ? app.quote(status.gehoert) : '';
        this.heardText.hidden = !status.gehoert || !isDone;
        rebuildIfChanged(
          this.help,
          [
            isSilent,
            status.grund === 'stumm' || isBlocked,
            status.grund === 'keine_taste' && !isDone && !isChoosing,
          ],
          () => {
            this.micControl = isSilent ? app.controls.mikrofon('ohr.mikrofon') : null;
            return this.micControl?.element;
          },
          (status.grund === 'stumm' || isBlocked) &&
            !isDone &&
            makeButton(tr('s.hallo.einstellung'), () => click('einstellung')),
          status.grund === 'keine_taste' &&
            !isDone &&
            !isChoosing &&
            makeButton(tr('s.hallo.taste'), () => click('taste')),
        );
        app.views.einrichten.frame.dataset.eng = isSilent || isDone || !status.hoert ? 'ja' : '';
        this.micControl?.refresh(what);
        setMetering(isSilent);
        this.help.hidden = !this.help.children.length;
        rebuildIfChanged(
          this.extras,
          [isChoosing, isDone, status.hoert, status.grund],
          isChoosing
            ? textButton(tr('abbrechen'), () => click('abbrechen'))
            : isDone
              ? null
              : [
                  status.hoert &&
                    status.grund !== 'keine_taste' &&
                    textButton(tr('s.hallo.taste'), () => click('taste')),
                  status.hoert &&
                    !status.grund &&
                    textButton(tr('s.hallo.mik'), () => click('klemmt')),
                  textButton(tr('s.hallo.sprache'), () => click('sprache')),
                ],
        );
      },
      close() {
        setMetering(false);
      },
    },
    name: {
      title: status =>
        status.stand === 'gut'
          ? tr('s.name.ja', { name: callName(status) })
          : status.phase === 'rufen'
            ? tr('s.name.rufen')
            : tr('s.name'),
      sentence: status =>
        status.stand === 'gut' || status.phase === 'rufen'
          ? ''
          : tr(status.hoert ? 's.name.s' : 's.name.s.klick'),
      canGoOn: () => true,
      build() {
        this.heardText = make('p', { class: 'gehoert' });
        this.field = make('input', {
          type: 'text',
          class: 'gross',
          'aria-label': tr('s.name'),
          maxlength: '24',
          autocomplete: 'off',
          spellcheck: 'false',
          value: readStatus().wert,
          oninput: () => {
            this.isTyping = true;
          },
        });
        this.knownValue = readStatus().wert;
        this.isTyping = false;
        this.form = make(
          'form',
          {
            onsubmit: event => {
              event.preventDefault();
              goOn();
            },
          },
          this.field,
        );
        this.choices = make('div', { class: 'vorschlaege' });
        return [this.heardText, this.form, this.choices];
      },
      refresh(status) {
        const isFree = status.phase !== 'rufen' && status.stand !== 'gut';
        this.form.hidden = this.choices.hidden = !isFree;
        this.heardText.hidden = isFree || (!status.gehoert && status.phase !== 'rufen');
        this.heardText.textContent =
          status.phase === 'rufen' && status.stand !== 'gut'
            ? app.quote(tr('s.name.ruf', { name: callName(status) }))
            : status.gehoert
              ? app.quote(status.gehoert)
              : '';
        // never overwrite a name the user is typing
        if (status.wert !== this.knownValue) {
          this.knownValue = status.wert;
          if (!this.isTyping || !isFree) {
            this.field.value = status.wert;
            this.isTyping = false;
          }
        }
        rebuildIfChanged(this.choices, status.wahl, () =>
          status.wahl
            .filter(choice => choice.id !== status.wert)
            .map(choice =>
              makeButton(choice.name, () => {
                this.isTyping = false;
                click('wahl', choice.id);
              }),
            ),
        );
      },
      focus() {
        this.field.focus({ preventScroll: true });
        this.field.select();
      },
    },
    anrede: {
      title: status =>
        status.stand === 'gut' && status.wert
          ? tr('s.anrede.da', { nutzer: status.wert })
          : tr('s.anrede'),
      sentence: () => '',
      canGoOn: () => true,
      build() {
        const status = readStatus(),
          field = (this.field = make('input', {
            type: 'text',
            class: 'feld',
            'aria-labelledby': 'en',
            maxlength: '40',
            autocomplete: 'off',
            spellcheck: 'false',
            placeholder: tr('s.anrede.leer'),
            value: status.wert,
            oninput: () => {
              this.isTyping = true;
            },
          }));
        this.knownValue = status.wert;
        this.isTyping = false;
        this.options = status.wahl.map(choice =>
          make(
            'label',
            { class: 'gross' },
            make('input', {
              type: 'radio',
              class: 'punkt',
              name: 'ea',
              value: choice.id,
              onchange: () => click('wahl', choice.id),
            }),
            make('span', {}, tr('s.anrede.' + choice.id)),
          ),
        );
        this.label = make('label', { id: 'en', class: 'matt' }, tr('s.anrede.nutzer'));
        return [
          this.options.length
            ? make(
                'div',
                { class: 'gewaehlt', role: 'radiogroup', 'aria-label': tr('e.anrede') },
                this.options,
              )
            : null,
          this.label,
          make(
            'form',
            {
              onsubmit: event => {
                event.preventDefault();
                goOn();
              },
            },
            field,
          ),
        ].filter(Boolean);
      },
      refresh(status) {
        for (const label of this.options)
          label.firstChild.checked = !!status.wahl.find(
            choice => choice.id === label.firstChild.value,
          )?.gewaehlt;
        if (status.wert !== this.knownValue) {
          this.knownValue = status.wert;
          if (!this.isTyping || status.stand === 'gut') {
            this.field.value = status.wert;
            this.isTyping = false;
          }
        }
        if (status.phase === 'nur_name' && this.phase !== 'nur_name')
          this.field.focus({ preventScroll: true });
        this.phase = status.phase;
      },
    },
    stimme: {
      title: status => tr(status.stand === 'gut' ? 's.stimme.so' : 's.stimme'),
      sentence: () => '',
      canGoOn: () => true,
      build() {
        this.choices = make('div', {
          class: 'karte',
          role: 'radiogroup',
          'aria-label': tr('e.mund.stimme'),
        });
        this.muteSwitch = make('input', {
          type: 'checkbox',
          role: 'switch',
          class: 'schalter',
          onchange: () =>
            app.change('mund.redet', this.muteSwitch.checked ? 'nichts' : 'normal', true),
        });
        this.muteLabel = make(
          'label',
          { class: 'leiser' },
          this.muteSwitch,
          make('span', {}, tr('s.stimme.ohne')),
        );
        return [this.choices, this.muteLabel];
      },
      refresh(status) {
        rebuildIfChanged(
          this.choices,
          status.wahl.map(choice => [choice.id, choice.name, choice.art]),
          () =>
            status.wahl.map(choice =>
              make(
                'div',
                { class: 'reihe' },
                make(
                  'label',
                  { class: 'fuell' },
                  make('input', {
                    type: 'radio',
                    class: 'punkt',
                    name: 'es',
                    value: choice.id,
                    onchange: () => click('wahl', choice.id),
                  }),
                  make(
                    'span',
                    { class: 'was' },
                    make('b', {}, choice.name),
                    make(
                      'small',
                      {},
                      app.hasText('stimme.' + choice.art) ? tr('stimme.' + choice.art) : '',
                    ),
                  ),
                ),
                make(
                  'div',
                  { class: 'welle', 'aria-hidden': 'true', hidden: true },
                  [6, 12, 20, 14, 18, 9, 15, 7].map((x, index) =>
                    make('i', { stil: { '--h': x + 'px', '--i': index } }),
                  ),
                ),
                make('button', {
                  type: 'button',
                  class: 'k klein',
                  onclick: () => click('probe', choice.id),
                }),
              ),
            ),
        );
        status.wahl.forEach((choice, index) => {
          const row = this.choices.children[index],
            button = row.querySelector('button'),
            label = tr(choice.spielt ? 'genug' : 'anhoeren');
          row.querySelector('input').checked = !!choice.gewaehlt;
          row.querySelector('.welle').hidden = !choice.spielt;
          if (button.textContent !== label) {
            button.replaceChildren(
              symbol(choice.spielt ? 'stopp' : 'spiel'),
              make('span', {}, label),
            );
            button.setAttribute('aria-label', `${label}: ${choice.name}`);
          }
        });
        this.muteLabel.hidden = app.valueOf('mund.redet') === undefined;
        this.muteSwitch.checked = app.valueOf('mund.redet') === 'nichts';
      },
    },
    aussehen: {
      title: () => tr('s.aussehen'),
      sentence: () => '',
      canGoOn: () => true,
      build() {
        this.pictures = app.boardPictures(value => click('wahl', value));
        this.options = app.controls.segment('buehne.schrift', { values: [1, 1.15, 1.3] });
        this.options.element.querySelector('small')?.remove();
        return [this.pictures.element, this.options.element];
      },
      refresh(status) {
        this.pictures.refresh(status.wahl.find(choice => choice.gewaehlt)?.id || 'dunkel');
        this.options.refresh();
        this.options.element.hidden = app.valueOf('buehne.schrift') === undefined;
      },
    },
    denken: {
      title: status => tr(status.stand === 'gut' ? 's.denken.da' : 's.denken'),
      sentence: () => tr('s.denken.s'),
      canGoOn: status => status.stand === 'gut',
      build() {
        this.choices = make('div', { class: 'stapel' });
        this.details = make('p', { class: 'mehr' });
        return [this.details, this.choices];
      },
      refresh(status) {
        rebuildIfChanged(this.choices, [status.wahl, status.stand, status.phase], () =>
          status.wahl.map(choice => {
            const isCurrent = choice.gewaehlt && status.phase,
              isDone = choice.gewaehlt && status.stand === 'gut';
            return make(
              'button',
              {
                type: 'button',
                class: 'wahl' + (choice.gewaehlt ? ' an' : ''),
                disabled: status.phase === 'prueft' || (status.stand === 'gut' && !isDone),
                onclick: () => click('wahl', choice.id),
              },
              make(
                'span',
                { class: 'was' },
                make('b', {}, tr('e.gehirn.weg.' + choice.id)),
                make(
                  'small',
                  {},
                  isDone
                    ? tr('s.denken.da')
                    : isCurrent
                      ? tr('s.denken.' + status.phase)
                      : tr(`e.gehirn.weg.${choice.id}.s`),
                ),
              ),
              symbol(isDone ? 'ok' : 'rechts'),
            );
          }),
        );
        this.details.textContent = status.mehr;
        this.details.hidden = !status.mehr;
      },
    },
    auftrag: {
      title: status =>
        status.stand === 'gut'
          ? tr('s.auftrag.da')
          : status.phase === 'laeuft'
            ? state.status.tut || tr('s.auftrag.tut')
            : tr('s.auftrag'),
      sentence: status =>
        status.stand === 'gut'
          ? tr('s.auftrag.da.s')
          : status.phase === 'laeuft'
            ? state.status.schritt || ''
            : tr(status.hoert ? 's.auftrag.s' : 's.auftrag.s.klick'),
      canGoOn: status => status.stand === 'gut',
      build() {
        this.choices = make('div', { class: 'stapel' });
        this.stopButton = makeButton(tr('anhalten'), () => click('anhalten'), { icon: 'stopp' });
        this.earlySwitch = make('input', {
          type: 'checkbox',
          role: 'switch',
          class: 'schalter',
          onchange: () => app.change('gehirn.vorausdenken', this.earlySwitch.checked, true),
        });
        this.earlyLabel = make(
          'label',
          { class: 'leiser' },
          this.earlySwitch,
          make('span', {}, tr('s.auftrag.frueh')),
        );
        this.pictureNote = make(
          'div',
          { class: 'stapel' },
          make('p', { class: 'nachsatz' }, tr('s.auftrag.bilder')),
          this.earlyLabel,
        );
        return [this.choices, this.stopButton, this.pictureNote];
      },
      // Says where the pictures go before the first task. The switch only exists if a picture is
      // sent while the user is still speaking.
      refresh(status) {
        this.pictureNote.hidden = !status.bilder || status.stand === 'gut';
        this.earlyLabel.hidden =
          status.bilder !== 'frueh' || app.valueOf('gehirn.vorausdenken') === undefined;
        this.earlySwitch.checked = app.valueOf('gehirn.vorausdenken') !== false;
        this.stopButton.hidden = status.phase !== 'laeuft';
        rebuildIfChanged(
          this.choices,
          status.wahl.map(choice => choice.name),
          () =>
            status.wahl.map(choice =>
              make(
                'button',
                { type: 'button', class: 'wahl', onclick: () => click('wahl', choice.id) },
                make('span', { class: 'was' }, make('q', {}, choice.name)),
                symbol('pfeil'),
              ),
            ),
        );
        for (const button of this.choices.children)
          button.disabled = status.phase === 'laeuft' || status.stand === 'gut';
      },
    },
    anhalten: {
      title: status =>
        tr(
          status.stand === 'gut'
            ? 's.anhalten.da'
            : status.phase === 'nicht'
              ? 's.anhalten.nicht'
              : 's.anhalten',
        ),
      sentence: status => tr(status.stand === 'gut' ? 's.anhalten.da.s' : 's.anhalten.s'),
      canGoOn: status => status.stand === 'gut',
      build() {
        this.ways = Object.fromEntries(
          ['esc', 'pause', 'sag'].map(key => [
            key,
            make('li', {}, checkMark(), make('div', {}, tr('stopp.' + key))),
          ]),
        );
        this.choices = make('div', { class: 'nebenbei' });
        return [make('ul', { class: 'haken' }, Object.values(this.ways)), this.choices];
      },
      refresh(status) {
        for (const [key, entry] of Object.entries(this.ways))
          entry.classList.toggle('an', status.stand === 'gut' && status.wie === key);
        this.ways.sag.hidden = !status.hoert;
        rebuildIfChanged(
          this.choices,
          [status.phase],
          status.phase === 'zaehlt'
            ? makeButton(tr('anhalten'), () => click('anhalten'), { icon: 'stopp' })
            : status.phase === 'nicht'
              ? makeButton(tr('nochmal'), () => click('nochmals'))
              : null,
        );
      },
    },
    nie: {
      title: () => tr('s.nie'),
      sentence: () => '',
      canGoOn: () => true,
      build() {
        this.answer = make('p', { class: 'nachsatz', 'aria-live': 'polite' });
        return [
          make(
            'ul',
            { class: 'nie' },
            [1, 2, 3].map(i => make('li', {}, symbol('schloss'), tr('s.nie.' + i))),
          ),
          this.answer,
        ];
      },
      refresh(status) {
        const text =
          status.stand === 'gut'
            ? status.satz || tr('s.nie.nein')
            : tr(
                status.phase === 'karte'
                  ? status.hoert
                    ? 's.nie.karte'
                    : 's.nie.karte.klick'
                  : 's.nie.s',
              );
        if (this.answer.textContent !== text) this.answer.textContent = text;
      },
      hidesSentence: true,
    },
  };

  // a nervous double click on "Next" must not skip a step
  const singleClick = action => event => {
    if (!(event?.detail > 1)) action();
  };
  const goOn = () => click('weiter');
  // Name, form of address, language, look and key come with the state, so the whole page changes
  // together with the conversation.
  let isApplying = false;
  function applyValues(status) {
    const changed = Object.entries(status.werte || {}).filter(
      ([id, value]) => state.values[id] !== value,
    );
    if (isApplying || !changed.length) return;
    for (const [id, value] of changed) app.confirm(id, value);
    isApplying = true;
    try {
      app.refresh(
        'einstellungen',
        changed.map(entry => entry[0]),
      );
    } finally {
      isApplying = false;
    }
  }
  let askedAt = 0;
  // The API key is never entered here: the app opens its own dialog.
  const askForKey = status => {
    if (status.phase === 'schluessel' && askedAt !== status.gang) {
      askedAt = status.gang;
      send({ art: 'tu', was: 'verbinden', weg: 'api' });
    }
  };
  app.views.einrichten = {
    title: 'seite.einrichten',
    hasOwnLayout: true,
    build(container) {
      this.heading = make('h1', { tabindex: '-1', 'aria-live': 'polite' });
      this.sentence = make('p', { class: 'zeile', 'aria-live': 'polite' });
      this.content = make('div', { class: 'probe' });
      this.timeLeft = make('span', {});
      this.laterButton = make('button', {
        type: 'button',
        class: 'leise',
        onclick: singleClick(() => click('spaeter')),
      });
      this.skipButton = make('button', {
        type: 'button',
        class: 'leise',
        onclick: singleClick(goOn),
      });
      this.nextButton = makeButton(' ', singleClick(goOn), { kind: 'voll' });
      this.step = null;
      this.shownStep = '';
      container.append(
        (this.frame = make(
          'div',
          { class: 'gespraech' },
          make('div', { class: 'links' }, this.heading, this.sentence, this.content),
          placeFigure(440),
          make(
            'footer',
            {},
            this.timeLeft,
            this.laterButton,
            make('span', { class: 'platz' }),
            this.skipButton,
            this.nextButton,
          ),
        )),
      );
      // no conversation is running (any more), or the state is about to arrive
      if (STEPS[readStatus().schritt]) this.refresh('einrichten');
      else {
        this.showLoading();
        setTimeout(
          () => {
            if (this.frame.isConnected && !STEPS[readStatus().schritt]) app.show('start');
          },
          state.setup.schritt === '' ? 0 : 2500,
        );
      }
    },
    showLoading() {
      this.heading.textContent = tr('start.laedt');
      for (const element of [this.sentence, this.laterButton, this.skipButton, this.nextButton])
        element.hidden = true;
    },
    setStep(name) {
      this.step?.close?.();
      this.shownStep = name;
      this.step = STEPS[name];
      this.step.phase = '';
      this.frame.dataset.schritt = name;
      this.content.className = 'probe s-' + name;
      this.content.replaceChildren(...this.step.build());
    },
    // Language or form of address changed: rebuild the current step with new texts and keep what is
    // in the input.
    rebuild() {
      if (!this.step) return;
      const field = this.step.field,
        text = field?.value,
        wasTyping = this.step.isTyping,
        hadFocus = field && document.activeElement === field;
      this.setStep(this.shownStep);
      if (this.step.field && wasTyping) {
        this.step.field.value = text;
        this.step.isTyping = true;
      }
      if (hadFocus) this.step.field?.focus({ preventScroll: true });
      this.refresh('alles');
    },
    goUp() {
      click('zurueck');
      return true;
    },
    isTopLevel: () => readStatus().erster !== false,
    refresh(what) {
      const status = readStatus();
      if (state.setup.schritt === '') return app.show('start');
      if (!STEPS[status.schritt]) return;
      if (what === 'einrichten') applyValues(status);
      const isNewStep = status.schritt !== this.shownStep,
        isFirst = !this.shownStep;
      if (isNewStep) this.setStep(status.schritt);
      this.step.refresh(status, what);
      const title = this.step.title(status),
        sentence = this.step.hidesSentence ? '' : status.satz || this.step.sentence(status),
        canGoOn = this.step.canGoOn(status),
        isOnlyStep = status.schritte?.length === 1;
      if (this.heading.textContent !== title) this.heading.textContent = title;
      if (this.sentence.textContent !== sentence) this.sentence.textContent = sentence;
      this.sentence.hidden = !sentence;
      this.sentence.classList.toggle('sagt', !!status.satz && status.stand !== 'gut');
      this.timeLeft.textContent = isOnlyStep
        ? ''
        : tr(
            'zeit.' +
              (status.erster && !status.wieder ? 3 : status.rest > 3 ? 2 : status.rest > 0 ? 1 : 0),
          );
      this.laterButton.textContent = tr('s.spaeter');
      this.laterButton.hidden = (!status.rest && !isOnlyStep) || (isOnlyStep && canGoOn);
      this.skipButton.textContent = tr('ueberspringen');
      this.skipButton.hidden = canGoOn || isOnlyStep;
      this.nextButton.hidden = !canGoOn;
      this.nextButton.lastChild.textContent = tr(status.rest ? 'weiter' : 'fertig');
      state.pose = status.haltung;
      app.updateFigure(state.pose);
      if (isNewStep) {
        app.updateHeader();
        if (this.step.focus) this.step.focus();
        else this.heading.focus({ preventScroll: true });
      }
      askForKey(status);
      if (isFirst) click('da');
    },
    close() {
      click('fort');
      this.step?.close?.();
      this.step = null;
      this.shownStep = '';
      state.pose = '';
      app.updateFigure();
    },
  };
  // If the window is closed, the conversation continues by voice. When it opens again its state is
  // outdated, so ask the core for a new one.
  document.addEventListener('visibilitychange', () => {
    const view = app.views.einrichten;
    if (view.step && view.frame.isConnected) click(document.hidden ? 'fort' : 'da');
  });
})();
