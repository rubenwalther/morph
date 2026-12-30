// The settings, grouped by what the user wants to do. Each row is one setting and applies
// immediately. Only settings that matter in daily use are listed; everything technical stays in
// einstellungen.toml. Anything else the core reports arrives as "extra" and gets a plain row.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeButton, makeRoundButton, change, valueOf, clamp } = app;
  const SECTIONS = [
    {
      id: 'name',
      icon: 'name',
      rows: [
        ['name', 'rufname'],
        ['nutzer', 'text'],
        ['anrede', 'segment', { values: ['sie', 'du'] }],
        ['sprache', 'segment', { values: ['de', 'en'] }],
      ],
    },
    {
      id: 'stimme',
      icon: 'ton',
      rows: [
        ['mund.redet', 'wahl', { values: ['normal', 'wenig', 'nichts'] }],
        ['mund.stimme', 'stimme', { onlyIf: values => values['mund.redet'] !== 'nichts' }],
        [
          'mund.tempo',
          'schieber',
          {
            min: 0.65,
            max: 1.6,
            step: 0.05,
            leftWord: 'langsam',
            rightWord: 'schnell',
            onlyIf: values => values['mund.redet'] !== 'nichts',
            afterwards: () => send({ art: 'tu', was: 'anhoeren', stimme: valueOf('mund.stimme') }),
          },
        ],
        [
          'mund.lautstaerke',
          'zahl',
          {
            steps: [20, 40, 60, 80, 100],
            text: percent => percent + ' %',
            onlyIf: values => values['mund.redet'] !== 'nichts',
          },
        ],
        [
          'mund.nicht_hineinreden',
          'schalter',
          { onlyIf: values => values['mund.redet'] !== 'nichts' },
        ],
      ],
    },
    {
      id: 'zuhoeren',
      icon: 'mik',
      rows: [
        ['ohr.hoert', 'wahl', { values: ['name', 'frei', 'taste', 'immer'] }],
        ['ohr.frei_handeln', 'schalter', { onlyIf: values => values['ohr.hoert'] === 'frei' }],
        ['ohr.mikrofon', 'mikrofon'],
        ['tasten.sprechen', 'taste'],
        [
          'erstprobe',
          'knopf',
          { onClick: () => send({ art: 'tu', was: 'erstprobe', tat: 'neu', wert: '' }) },
        ],
        ['ohr.woerter', 'woerter'],
        ['ohr.zweisprachig', 'schalter'],
      ],
    },
    {
      id: 'aussehen',
      icon: 'aussehen',
      rows: [
        ['buehne.aussehen', 'aussehen'],
        ['buehne.schrift', 'segment', { values: [1, 1.15, 1.3] }],
        ['buehne.figur', 'segment', { values: [0.8, 1, 1.25, 1.5] }],
        ['buehne.skin', 'segment', { values: ['morph', 'aurora'] }],
        [
          'aurora.bewegung',
          'segment',
          {
            values: ['bogen', 'tropfen', 'strom'],
            isSub: true,
            onlyIf: values => values['buehne.skin'] === 'aurora',
          },
        ],
        [
          'aurora.look',
          'segment',
          {
            values: ['auto', 'perle', 'aurora'],
            isSub: true,
            onlyIf: values => values['buehne.skin'] === 'aurora',
          },
        ],
        [
          'aurora.plopp',
          'schalter',
          { isSub: true, onlyIf: values => values['buehne.skin'] === 'aurora' },
        ],
        ['buehne.klein', 'schalter'],
        ['buehne.stammplatz', 'schalter', { onlyIf: values => values['buehne.skin'] !== 'aurora' }],
        ['buehne.zeiger', 'schalter'],
        ['buehne.rahmen', 'schalter'],
        ['versuche.zeigen', 'schalter'],
        [
          'hand.klickpause_s',
          'zahl',
          {
            steps: [0, 0.25, 0.5, 1, 1.5, 2, 3],
            text: seconds => (seconds ? tr('sek', { n: seconds }) : tr('sofort')),
          },
        ],
        ['buehne.videomodus', 'schalter'],
        ['buehne.video_stumm', 'schalter', { isSub: true }],
        [
          'buehne.video_untertitel',
          'schalter',
          { isSub: true, onlyIf: values => values['buehne.videomodus'] },
        ],
        [
          'versuche.ohne_blinzeln',
          'schalter',
          { isSub: true, onlyIf: values => values['buehne.videomodus'] },
        ],
      ],
    },
    {
      id: 'darf',
      icon: 'darf',
      rows: [
        ['freigabe.karten', 'wahl', { values: ['immer', 'wichtig'] }],
        ['freigabe.erklaeren', 'schalter'],
        ['wannfragt', 'wannfragt'],
        [
          'freigabe.countdown_s',
          'zahl',
          { steps: [1, 2, 3, 5, 10], text: seconds => tr('sek', { n: seconds }) },
        ],
        ['freigabe.countdown_nur_mit_taste', 'schalter'],
        ['freigabe.ja_ohne_taste', 'schalter'],
        ['freigabe.einstellungen_nur_mit_taste', 'schalter'],
        ['pfoertner.zahlwoerter', 'schalter'],
        ['versuche.zuschauen', 'schalter'],
        ['versuche.datei_schreiben', 'schalter'],
        ['lernen.umstellen', 'schalter'],
      ],
    },
    { id: 'addons', icon: 'addons', rows: [['addons', 'addons']] },
    {
      id: 'denken',
      icon: 'denken',
      rows: [
        [
          'gehirn.weg',
          'wahl',
          {
            values: ['abo', 'api', 'lokal'],
            beside: value =>
              !(state.choices['gehirn.weg'] || []).find(option => option.wert === value)?.fehlt
                ? null
                : makeButton(tr('einrichten'), () =>
                    send({ art: 'tu', was: 'verbinden', weg: value }),
                  ),
          },
        ],
        ['gehirn.modell', 'modell', { onlyIf: values => values['gehirn.weg'] !== 'lokal' }],
        [
          'gehirn.gruendlichkeit',
          'stufen',
          {
            values: ['low', 'medium', 'high', 'xhigh', 'max'],
            onlyIf: values => values['gehirn.weg'] !== 'lokal',
          },
        ],
        ['gehirn.vorausdenken', 'schalter', { onlyIf: values => values['gehirn.weg'] === 'abo' }],
        [
          'gehirn.konto',
          'segment',
          {
            values: ['privat', 'second'],
            onlyIf: () => (state.choices['gehirn.konto'] || []).length > 1,
          },
        ],
        ['kosten', 'kosten', { onlyIf: values => (values['gehirn.weg'] || 'api') === 'api' }],
      ],
    },
    {
      id: 'schirme',
      icon: 'schirm',
      rows: [
        ['augen.bildschirm', 'schirm'],
        ['app.autostart', 'schalter'],
      ],
    },
    {
      id: 'versuche',
      icon: 'kolben',
      rows: [
        ['nochaus', 'nochaus'],
        ['wuensche', 'wuensche', { onlyIf: values => values['lernen.umstellen'] === true }],
      ],
    }, // everything that is still turned off (nochaus.js)
  ];
  const settingText = (id, suffix = '') =>
    app.hasText('e.' + id + suffix) ? tr('e.' + id + suffix, app.placeholders()) : '';
  // Rebuild a choice only when its options change. Otherwise a message arriving at the wrong moment
  // would swallow a click.
  function updateChoice(group, options, build, current) {
    const snapshot = JSON.stringify(options) + app.language();
    if (group.options !== snapshot) {
      group.options = snapshot;
      app.keepFocus(group, () => group.replaceChildren(...build()));
    }
    for (const radio of group.querySelectorAll('input[type=radio]'))
      radio.checked = radio.value === String(current);
  }
  let lastId = 0;
  const newId = () => 'e' + ++lastId;
  const caption = (id, labelId, description = settingText(id, '.s')) =>
    make(
      'div',
      { class: 'was' },
      make('b', { id: labelId }, settingText(id)),
      description && make('small', { id: labelId + 's' }, description),
    );

  // -- The controls: each returns { element, refresh() }
  const CONTROLS = {
    schalter(id) {
      const labelId = newId(),
        checkbox = make('input', {
          type: 'checkbox',
          role: 'switch',
          class: 'schalter',
          'aria-labelledby': labelId,
          'aria-describedby': labelId + 's',
          onchange: () => change(id, checkbox.checked),
        });
      return {
        element: make('label', { class: 'reihe' }, caption(id, labelId), checkbox),
        refresh: () => {
          checkbox.checked = !!valueOf(id);
        },
      };
    },
    // an action, not a setting
    knopf(id, options) {
      return {
        element: make(
          'div',
          { class: 'reihe' },
          caption(id, newId()),
          makeButton(settingText(id, '.k'), options.onClick),
        ),
        refresh: () => {},
      };
    },
    // the name of the second account comes from the core
    segment(id, options) {
      const labelId = newId(),
        labels = options.values.map(value =>
          make(
            'label',
            {},
            make('input', {
              type: 'radio',
              name: labelId,
              value: String(value),
              onchange: () => change(id, value),
            }),
            make('span', {}, settingText(id, '.' + value)),
          ),
        );
      return {
        element: make(
          'div',
          { class: 'reihe' },
          caption(id, labelId),
          make('div', { class: 'segment', role: 'radiogroup', 'aria-labelledby': labelId }, labels),
        ),
        refresh: () =>
          labels.forEach((label, i) => {
            label.firstChild.checked = valueOf(id) === options.values[i];
            const shownName = (state.choices[id] || []).find(
              option => option.wert === options.values[i],
            )?.name;
            if (shownName) label.lastChild.textContent = shownName;
          }),
      };
    },
    wahl(id, options) {
      const labelId = newId(),
        group = make('div', { role: 'radiogroup', 'aria-labelledby': labelId });
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', { id: labelId }, settingText(id)),
          make('div', { class: 'karte' }, group),
        ),
        refresh: () => {
          updateChoice(
            group,
            options.values.map(value => !!options.beside?.(value)),
            () =>
              options.values.map(value =>
                make(
                  'div',
                  { class: 'reihe' },
                  make(
                    'label',
                    { class: 'fuell' },
                    make('input', {
                      type: 'radio',
                      class: 'punkt',
                      name: labelId,
                      value,
                      onchange: () => change(id, value),
                    }),
                    make(
                      'span',
                      { class: 'was' },
                      make('b', {}, settingText(id, '.' + value)),
                      make('small', {}, settingText(id, '.' + value + '.s')),
                    ),
                  ),
                  options.beside?.(value),
                ),
              ),
            valueOf(id),
          );
        },
      };
    },
    text(id) {
      const labelId = newId(),
        field = make('input', {
          type: 'text',
          class: 'feld',
          'aria-labelledby': labelId,
          maxlength: '40',
          autocomplete: 'off',
          spellcheck: 'false',
          placeholder: settingText(id, '.leer'),
          onchange: () => change(id, field.value.trim()),
          onkeydown: event => {
            if (event.key === 'Enter') field.blur();
          },
        });
      return {
        element: make('div', { class: 'reihe' }, caption(id, labelId), field),
        refresh: () => {
          if (document.activeElement !== field) field.value = valueOf(id) || '';
        },
      };
    },
    // The name can be tested right away: call it and see whether it heard you.
    rufname(id) {
      const row = CONTROLS.text(id),
        button = makeButton(
          settingText(id, '.probe'),
          () => {
            const isWaiting = !state.callTest?.wartet;
            state.callTest = { wartet: isWaiting };
            send({ art: 'tu', was: 'rufprobe', an: isWaiting });
            app.refresh('ruf');
          },
          { icon: 'mik' },
        ),
        hint = row.element.querySelector('small'),
        usualHint = hint.textContent,
        refreshText = row.refresh;
      row.element.append(button);
      row.refresh = what => {
        refreshText();
        const test = state.callTest || {};
        if (what === 'ruf') {
          button.classList.toggle('wartet', !!test.wartet);
          button.lastChild.textContent = test.wartet ? tr('abbrechen') : settingText(id, '.probe');
          hint.textContent = test.wartet
            ? settingText(id, '.warte')
            : test.gehoert === true
              ? settingText(id, '.ja')
              : test.gehoert === false
                ? settingText(id, '.nein')
                : usualHint;
          hint.classList.toggle('gut', test.gehoert === true);
        }
      };
      return row;
    },
    schieber(id, options) {
      const labelId = newId(),
        slider = make('input', {
          type: 'range',
          class: 'schieber',
          min: String(options.min),
          max: String(options.max),
          step: String(options.step),
          'aria-labelledby': labelId,
          oninput: () => updateFill(),
          onchange: () => {
            change(id, +(+slider.value).toFixed(2));
            options.afterwards?.();
          },
        }),
        updateFill = () =>
          slider.style.setProperty(
            '--anteil',
            (slider.value - options.min) / (options.max - options.min),
          );
      return {
        element: make(
          'div',
          { class: 'reihe' },
          caption(id, labelId),
          make(
            'div',
            { class: 'zug' },
            make('span', { 'aria-hidden': 'true' }, tr(options.leftWord)),
            slider,
            make('span', { 'aria-hidden': 'true' }, tr(options.rightWord)),
          ),
        ),
        refresh: () => {
          if (document.activeElement !== slider || !slider.matches(':active'))
            slider.value = String(+valueOf(id) || 1);
          updateFill();
        },
      };
    },
    // Steps through fixed values. A value in between (edited by hand) is kept until the user
    // changes it.
    zahl(id, options) {
      const labelId = newId(),
        stepper = makeStepper(id, options, labelId);
      return {
        element: make('div', { class: 'reihe' }, caption(id, labelId), stepper.element),
        refresh: stepper.refresh,
      };
    },
    taste(id) {
      const labelId = newId(),
        button = make('button', {
          type: 'button',
          class: 'k',
          onclick: () => {
            const isWaiting = !state.talkKey.wartet;
            state.talkKey = { ...state.talkKey, wartet: isWaiting };
            send({ art: 'tu', was: 'taste_waehlen', an: isWaiting });
            app.refresh('taste');
          },
        }),
        keyCap = make('kbd', {}),
        heading = caption(id, labelId);
      return {
        element: make('div', { class: 'reihe' }, heading, keyCap, button),
        refresh: () => {
          const isWaiting = !!state.talkKey.wartet;
          keyCap.textContent = app
            .keyName(valueOf(id))
            .replace(/^(die|the) /, '')
            .replace(/^./, letter => letter.toUpperCase());
          keyCap.hidden = isWaiting;
          button.textContent = isWaiting ? tr('abbrechen') : settingText(id, '.k');
          heading.lastChild.textContent = isWaiting
            ? settingText(id, '.warte')
            : settingText(id, '.s');
          heading.classList.toggle('dran', isWaiting);
        },
      };
    },
    mikrofon(id) {
      const labelId = newId(),
        select = make('select', {
          class: 'feld',
          'aria-labelledby': labelId,
          onchange: () => change(id, select.value),
        }),
        levelBars = make(
          'div',
          { class: 'pegel', 'aria-hidden': 'true' },
          Array.from({ length: 24 }, (_, i) => make('i', { stil: { '--i': i } })),
        );
      return {
        usesMic: true,
        element: make(
          'div',
          { class: 'reihe hoch' },
          caption(id, labelId),
          make(
            'div',
            { class: 'stapel' },
            make('div', { class: 'auswahl' }, select, symbol('rechts')),
            levelBars,
          ),
        ),
        refresh: () => {
          const options = [
              { wert: '', name: settingText(id, '.windows') },
              ...(state.choices[id] || []),
            ],
            current = String(valueOf(id) || '');
          if (!options.some(option => String(option.wert) === current))
            options.push({
              wert: current,
              name: settingText(id, '.weg').replace('{was}', current),
            });
          const snapshot = JSON.stringify(options);
          if (select.options !== snapshot) {
            select.options = snapshot;
            select.replaceChildren(
              ...options.map(option => make('option', { value: option.wert }, option.name)),
            );
          }
          select.value = valueOf(id) || '';
        },
      };
    },
    woerter(id) {
      const labelId = newId(),
        list = make('div', { class: 'worte' }),
        readWords = () =>
          String(valueOf(id) || '')
            .split(',')
            .map(word => word.trim())
            .filter(Boolean),
        saveWords = words => change(id, words.join(', '));
      const field = make('input', {
          type: 'text',
          class: 'feld',
          placeholder: settingText(id, '.neu'),
          'aria-label': settingText(id, '.neu'),
          maxlength: '40',
          autocomplete: 'off',
          spellcheck: 'false',
        }),
        form = make(
          'form',
          {
            onsubmit: event => {
              event.preventDefault();
              const words = readWords(),
                added = field.value.replace(/,/g, ' ').trim();
              field.value = '';
              if (added && !words.some(word => word.toLowerCase() === added.toLowerCase()))
                saveWords([...words, added]);
              field.focus();
            },
          },
          field,
        );
      return {
        element: make('div', { class: 'reihe saeule' }, caption(id, labelId), list),
        refresh: () => {
          const isTyping = document.activeElement === field,
            snapshot = readWords().join();
          if (list.words === snapshot) return;
          list.words = snapshot;
          list.replaceChildren(
            ...readWords().map(word =>
              make(
                'span',
                { class: 'wortchen' },
                word,
                make(
                  'button',
                  {
                    type: 'button',
                    'aria-label': tr('entfernen', { was: word }),
                    onclick: () => {
                      saveWords(readWords().filter(other => other !== word));
                      field.focus();
                    },
                  },
                  symbol('zu'),
                ),
              ),
            ),
            form,
          );
          if (isTyping) field.focus();
        },
      };
    },
    stimme(id) {
      const labelId = newId(),
        group = make('div', { role: 'radiogroup', 'aria-labelledby': labelId });
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', { id: labelId }, settingText(id)),
          make('div', { class: 'karte' }, group),
        ),
        refresh: () => {
          const voices = state.choices[id] || [],
            isPlaying = voice => state.playingVoice === voice.wert;
          updateChoice(
            group,
            voices,
            () =>
              voices.map(voice => {
                const provider = String(voice.wert).split(':')[0];
                return make(
                  'div',
                  { class: 'reihe' },
                  make(
                    'label',
                    { class: 'fuell' },
                    make('input', {
                      type: 'radio',
                      class: 'punkt',
                      name: labelId,
                      value: voice.wert,
                      disabled: !!voice.mb,
                      onchange: () => change(id, voice.wert),
                    }),
                    make(
                      'span',
                      { class: 'was' },
                      make('b', {}, voice.name),
                      make(
                        'small',
                        {},
                        voice.satz ||
                          (app.hasText('stimme.' + provider) ? tr('stimme.' + provider) : ''),
                      ),
                    ),
                  ),
                  make(
                    'div',
                    { class: 'welle', 'aria-hidden': 'true', hidden: true },
                    [6, 12, 20, 14, 18, 9, 15, 7].map((height, i) =>
                      make('i', { stil: { '--h': height + 'px', '--i': i } }),
                    ),
                  ),
                  make('button', {
                    type: 'button',
                    class: 'k klein',
                    onclick: () =>
                      send(
                        voice.mb
                          ? { art: 'tu', was: 'stimme_laden', stimme: voice.wert }
                          : {
                              art: 'tu',
                              was: 'anhoeren',
                              stimme: isPlaying(voice) ? '' : voice.wert,
                            },
                      ),
                  }),
                );
              }),
            valueOf(id),
          );
          voices.forEach((voice, i) => {
            const row = group.children[i],
              button = row.querySelector('button.k'),
              label = voice.mb
                ? tr('laden', { mb: voice.mb })
                : isPlaying(voice)
                  ? tr('genug')
                  : tr('anhoeren');
            row.querySelector('.welle').hidden = !isPlaying(voice);
            if (button.textContent !== label) {
              button.replaceChildren(
                symbol(isPlaying(voice) ? 'stopp' : voice.mb ? 'plus' : 'spiel'),
                make('span', {}, label),
              );
              button.setAttribute('aria-label', `${label}: ${voice.name}`);
            }
          });
        },
      };
    },
    aussehen(id) {
      const pictures = boardPictures(value => change(id, value));
      return {
        element: pictures.element,
        refresh: () => pictures.refresh(valueOf(id) || 'dunkel'),
      };
    },
    // Not a switch but the answer to "What does it do without asking?". The seconds follow the
    // countdown setting below.
    wannfragt() {
      const countdownTitle = make('b', {}),
        title = make('h2', {}),
        atOnceText = make('span', {}),
        askText = make('span', {}),
        line = (kind, icon, title, description) =>
          make(
            'li',
            { class: kind },
            symbol(icon),
            make('div', {}, title, make('small', {}, description)),
          );
      return {
        isStandalone: true,
        element: make(
          'div',
          { class: 'block' },
          title,
          make(
            'ul',
            { class: 'wann' },
            line('sofort', 'pfeil', make('b', {}, tr('w.sofort')), atOnceText),
            line('kurz', 'nochmal', countdownTitle, tr('w.kurz.s')),
            line('ja', 'halt', make('b', {}, tr('w.ja')), askText),
            line('nie', 'schloss', make('b', {}, tr('w.nie')), tr('w.nie.s')),
          ),
        ),
        refresh: () => {
          const suffix = valueOf('freigabe.karten') === 'wichtig' ? '.wichtig' : '';
          title.textContent = tr('w.kopf' + suffix);
          atOnceText.textContent = tr('w.sofort.s' + suffix);
          askText.textContent = tr('w.ja.s' + suffix);
          const countdown = +valueOf('freigabe.countdown_s') || 0,
            seconds =
              countdown && countdown + (String(valueOf('gehirn.modell')).includes('haiku') ? 2 : 0);
          countdownTitle.textContent =
            valueOf('gehirn.weg') === 'lokal'
              ? tr('w.kurz.lokal')
              : seconds < 2
                ? tr('w.kurz.' + seconds)
                : tr('w.kurz', { s: seconds });
        },
      };
    },
    modell(id) {
      const labelId = newId(),
        group = make('div', { role: 'radiogroup', 'aria-labelledby': labelId }),
        describe = model => {
          const family = ['haiku', 'sonnet', 'opus-5-6', 'opus', 'fable'].find(family =>
            String(model.wert).includes(family),
          );
          return model.satz || (family ? tr('m.' + family) : '');
        };
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', { id: labelId }, settingText(id)),
          make('div', { class: 'karte' }, group),
        ),
        refresh: () =>
          updateChoice(
            group,
            state.choices[id] || [],
            () =>
              (state.choices[id] || []).map(model =>
                make(
                  'label',
                  { class: 'reihe' },
                  make('input', {
                    type: 'radio',
                    class: 'punkt',
                    name: labelId,
                    value: model.wert,
                    onchange: () => change(id, model.wert),
                  }),
                  make(
                    'span',
                    { class: 'was' },
                    make('b', {}, model.name, model.empfohlen && make('em', {}, tr('empfohlen'))),
                    make('small', {}, describe(model)),
                  ),
                ),
              ),
            valueOf(id),
          ),
      };
    },
    stufen(id, options) {
      const labelId = newId(),
        lastStep = options.values.length - 1,
        output = make('output', {}),
        slider = make('input', {
          type: 'range',
          class: 'schieber',
          min: '0',
          max: String(lastStep),
          step: '1',
          'aria-labelledby': labelId,
          oninput: () => showStep(+slider.value),
          onchange: () => change(id, options.values[+slider.value]),
        }),
        showStep = step => {
          slider.style.setProperty('--anteil', step / lastStep);
          output.textContent = tr('g.' + options.values[step]);
          slider.setAttribute('aria-valuetext', output.textContent);
        };
      return {
        element: make(
          'div',
          { class: 'reihe' },
          caption(id, labelId),
          make('div', { class: 'zug stufen' }, output, slider),
        ),
        refresh: () => {
          if (slider.matches(':active')) return;
          const step = Math.max(0, options.values.indexOf(valueOf(id)));
          slider.value = String(step);
          showStep(step);
        },
      };
    },
    kosten(id) {
      const money = (amount, unused) =>
          `${amount % 1 && amount < 10 ? amount.toFixed(2) : amount} $`,
        limits = [
          ['kosten.je_tag', [1, 2, 5, 10, 20, 50], 'heute'],
          ['kosten.je_monat', [10, 20, 40, 80, 150, 300], 'monat'],
          ['kosten.je_auftrag', [0.25, 0.5, 1, 2, 5], null],
        ].map(([limitId, steps, period]) => {
          const labelId = newId(),
            stepper = makeStepper(limitId, { steps, text: money }, labelId),
            spentText = make('small', { id: labelId + 's' }),
            bar = period && make('div', { class: 'balken', 'aria-hidden': 'true' }, make('i', {}));
          return {
            element: make(
              'div',
              { class: 'reihe' },
              make(
                'div',
                { class: 'was' },
                make('b', { id: labelId }, settingText(limitId)),
                period && spentText,
                bar,
              ),
              stepper.element,
            ),
            refresh: () => {
              stepper.refresh();
              if (!period) return;
              const spent = +state.costs[period] || 0;
              spentText.textContent = tr('kosten.von', { a: spent.toFixed(2) + ' $' });
              bar.firstChild.style.width =
                clamp(spent / (+valueOf(limitId) || 1), 0, 1) * 100 + '%';
              bar.classList.toggle('voll', spent >= (+valueOf(limitId) || 1) * 0.9);
            },
          };
        });
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', {}, settingText(id)),
          make('p', { class: 'matt' }, settingText(id, '.s')),
          make(
            'div',
            { class: 'karte' },
            limits.map(row => row.element),
          ),
        ),
        refresh: () => limits.forEach(row => row.refresh()),
      };
    },
    // Requests it could not fulfil yet and wrote down: read-only, except for removing them
    wuensche(id) {
      const card = make('div', { class: 'karte' });
      let shown = null;
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', {}, settingText(id)),
          make('p', { class: 'matt' }, settingText(id, '.s')),
          card,
        ),
        refresh: () => {
          const snapshot = JSON.stringify(state.wishes) + app.language();
          if (snapshot === shown) return;
          shown = snapshot;
          app.keepFocus(card, () =>
            card.replaceChildren(
              ...(state.wishes.length
                ? state.wishes.map(wish =>
                    make(
                      'div',
                      { class: 'reihe' },
                      make(
                        'div',
                        { class: 'was' },
                        make('b', {}, wish.text),
                        wish.mal > 1 && make('small', {}, tr('wunsch.mal', { n: wish.mal })),
                      ),
                      makeRoundButton('weg', tr('wunsch.weg'), () =>
                        send({ art: 'tu', was: 'wunsch_weg', text: wish.text }),
                      ),
                    ),
                  )
                : [
                    make(
                      'div',
                      { class: 'reihe' },
                      make('div', { class: 'was' }, make('small', {}, settingText(id, '.leer'))),
                    ),
                  ]),
            ),
          );
        },
      };
    },
    // The screens, laid out as they are arranged. "maus" means it follows the mouse.
    schirm(id) {
      const labelId = newId(),
        plan = make('div', { class: 'schirme', role: 'radiogroup', 'aria-labelledby': labelId });
      return {
        element: make(
          'div',
          { class: 'block' },
          make('h2', { id: labelId }, settingText(id)),
          plan,
        ),
        refresh: () => {
          const screens = state.screens,
            current = String(valueOf(id) || 'maus'),
            left = Math.min(...screens.map(screen => screen.x), 0),
            top = Math.min(...screens.map(screen => screen.y), 0),
            totalWidth = Math.max(...screens.map(screen => screen.x + screen.b), 1) - left,
            totalHeight = Math.max(...screens.map(screen => screen.y + screen.h), 1) - top,
            scale = Math.min(420 / totalWidth, 150 / totalHeight);
          const radio = value =>
              make('input', {
                type: 'radio',
                class: 'punkt',
                name: labelId,
                value,
                onchange: () => change(id, value),
              }),
            nameOf = screen =>
              screen.name ||
              (app.hasText('schirm.' + screen.wert)
                ? tr('schirm.' + screen.wert)
                : tr('schirm.n', { n: screen.wert }));
          updateChoice(
            plan,
            screens,
            () => [
              make(
                'div',
                { class: 'karte' },
                make(
                  'label',
                  { class: 'reihe' },
                  radio('maus'),
                  make(
                    'span',
                    { class: 'was' },
                    make('b', {}, settingText(id, '.maus')),
                    make('small', {}, settingText(id, '.maus.s')),
                  ),
                ),
              ),
              screens.length > 1
                ? make(
                    'div',
                    {
                      class: 'plan',
                      stil: {
                        width: totalWidth * scale + 'px',
                        'aspect-ratio': `${totalWidth}/${totalHeight}`,
                      },
                    },
                    screens.map(screen =>
                      make(
                        'label',
                        {
                          class: 'monitor',
                          stil: {
                            left: ((screen.x - left) / totalWidth) * 100 + '%',
                            top: ((screen.y - top) / totalHeight) * 100 + '%',
                            width: `calc(${(screen.b / totalWidth) * 100}% - 6px)`,
                            height: `calc(${(screen.h / totalHeight) * 100}% - 6px)`,
                          },
                        },
                        radio(screen.wert),
                        make('span', {}, nameOf(screen)),
                      ),
                    ),
                  )
                : '',
            ],
            current,
          );
          plan.classList.toggle('alle', current === 'maus');
        },
      };
    },
    // settings the app does not know: the core supplies name and description
    extra(id, setting) {
      const labelId = newId(),
        heading = () =>
          make(
            'div',
            { class: 'was' },
            make('b', { id: labelId }, setting.name),
            setting.satz && make('small', { id: labelId + 's' }, setting.satz),
          );
      if (Array.isArray(setting.werte)) {
        const select = make(
          'select',
          {
            class: 'feld',
            'aria-labelledby': labelId,
            onchange: () => change(id, setting.werte[select.selectedIndex].wert),
          },
          setting.werte.map(option => make('option', { value: String(option.wert) }, option.name)),
        );
        return {
          element: make(
            'div',
            { class: 'reihe' },
            heading(),
            make('div', { class: 'auswahl' }, select, symbol('rechts')),
          ),
          refresh: () => {
            select.value = String(valueOf(id));
          },
        };
      }
      const checkbox = make('input', {
        type: 'checkbox',
        role: 'switch',
        class: 'schalter',
        'aria-labelledby': labelId,
        onchange: () => change(id, checkbox.checked),
      });
      return {
        element: make('label', { class: 'reihe' }, heading(), checkbox),
        refresh: () => {
          checkbox.checked = !!valueOf(id);
        },
      };
    },
  };
  function makeStepper(id, options, labelId) {
    const number = make('output', { 'aria-labelledby': labelId }),
      step = direction => {
        const current = +valueOf(id) || 0,
          target =
            direction > 0
              ? options.steps.find(step => step > current + 1e-9)
              : options.steps.findLast(step => step < current - 1e-9);
        if (target !== undefined) change(id, target);
      },
      lessButton = make(
        'button',
        {
          type: 'button',
          'aria-label': tr('weniger'),
          'aria-describedby': labelId,
          onclick: () => step(-1),
        },
        symbol('minus'),
      ),
      moreButton = make(
        'button',
        {
          type: 'button',
          'aria-label': tr('mehr'),
          'aria-describedby': labelId,
          onclick: () => step(1),
        },
        symbol('plus'),
      );
    return {
      element: make('div', { class: 'steller' }, lessButton, number, moreButton),
      refresh: () => {
        if (valueOf(id) === undefined) {
          number.textContent = '';
          lessButton.disabled = moreButton.disabled = true;
          return;
        }
        const value = +valueOf(id) || 0;
        number.textContent = options.text(value);
        lessButton.disabled = value <= options.steps[0];
        moreButton.disabled = value >= options.steps.at(-1);
      },
    };
  }
  // three small board previews to choose from, also used by the first start
  function boardPictures(onChoose) {
    const labelId = newId(),
      pictures = ['dunkel', 'hell', 'klassisch'].map(look => {
        const template = document.createElement('template');
        template.innerHTML =
          '<svg viewBox="0 0 120 44" aria-hidden="true"><path class="achse" d="M4 42h112"/><path d="M4 40C40 38 70 26 96 4"/></svg>';
        return make(
          'label',
          { class: 'bild ' + look },
          make(
            'span',
            { class: 'grund' },
            make('span', { class: 'kleintafel' }, tr('tafel'), template.content.firstChild),
          ),
          make(
            'span',
            { class: 'fuss' },
            make('input', {
              type: 'radio',
              class: 'punkt',
              name: labelId,
              value: look,
              onchange: () => onChoose(look),
            }),
            tr('e.buehne.aussehen.' + look),
          ),
        );
      });
    return {
      element: make(
        'div',
        { class: 'bilder', role: 'radiogroup', 'aria-label': tr('e.buehne.aussehen') },
        pictures,
      ),
      refresh: current =>
        pictures.forEach(picture => {
          const radio = picture.querySelector('input');
          radio.checked = radio.value === current;
        }),
    };
  }

  // -- Drawing a section: plain rows share a card, larger controls stand alone. Values the core has
  // not reported yet are greyed out: a wrong "off" would be worse than none.
  let rows = [],
    isMetering = false;
  function makeRow(id, kind, options = {}) {
    const row = CONTROLS[kind](id, options);
    row.id = id;
    row.onlyIf = options.onlyIf;
    if (options.isSub) row.element.classList.add('unter');
    return row;
  }
  function placeRows(parent, list) {
    let card = null;
    for (const row of list) {
      if (row.element.classList.contains('reihe')) {
        if (!card) parent.append((card = make('div', { class: 'karte' })));
        card.append(row.element);
      } else {
        card = null;
        parent.append(row.element);
      }
    }
  }
  function buildSection(id) {
    const section = SECTIONS.find(entry => entry.id === id) || SECTIONS[0],
      extra = state.extra.filter(entry => (entry.rubrik || 'versuche') === section.id);
    rows = [
      ...section.rows.map(([settingId, kind, options]) => makeRow(settingId, kind, options)),
      ...extra.map(entry => makeRow(entry.id, 'extra', entry)),
    ];
    // comes with its own title and description
    if (section.id === 'addons') {
      const element = make('section', { class: 'rubrik breit', 'aria-label': tr('r.addons') });
      placeRows(element, rows);
      return element;
    }
    const element = make(
      'section',
      { class: 'rubrik', 'aria-labelledby': 'rt' },
      make('h1', { id: 'rt', tabindex: '-1' }, tr('r.' + section.id)),
      make('p', { class: 'matt' }, tr('r.' + section.id + '.s')),
    );
    placeRows(element, rows);
    element.append(
      make(
        'p',
        { class: 'sag' },
        symbol('mik'),
        make('span', {}, tr('sagen'), ': ', make('q', {}, tr('r.' + section.id + '.sag'))),
      ),
    );
    return element;
  }
  function refreshRows(what, ids) {
    for (const row of rows) {
      try {
        row.refresh(what);
      } catch (error) {
        console.warn(row.id, String(error));
      }
      const lockReason = state.locked[row.id],
        isHidden = row.onlyIf ? !row.onlyIf(state.values) : false;
      row.element.hidden = isHidden;
      const isUnknown =
        !['kosten', 'wannfragt', 'wuensche', 'addons', 'erstprobe', 'nochaus'].includes(row.id) &&
        !(row.id in state.values);
      row.element.classList.toggle('unbekannt', isUnknown);
      row.element.classList.toggle('gesperrt', !!lockReason);
      showLockReason(row, lockReason);
      if (lockReason || isUnknown || row.isLocked)
        for (const control of row.element.querySelectorAll('input,button,select'))
          control.disabled = !!lockReason || isUnknown;
      row.isLocked = !!lockReason || isUnknown;
    }
    updateLevelMeter();
  }
  // only measure the microphone while the level meter is visible, which it is not in a closed
  // window
  function updateLevelMeter() {
    const isWanted = !document.hidden && rows.some(row => row.usesMic && !row.element.hidden);
    if (isWanted !== isMetering) {
      isMetering = isWanted;
      send({ art: 'tu', was: 'pegel', an: isWanted });
    }
  }
  document.addEventListener('visibilitychange', updateLevelMeter);
  // show why something is locked in the row itself, not just as a tooltip
  function showLockReason(row, reason) {
    const place = row.element.querySelector('.was') || row.element,
      shown = row.element.querySelector('.warum');
    if (shown?.textContent === (reason || '')) return;
    shown?.remove();
    if (reason) place.append(make('small', { class: 'warum' }, reason));
  }
  const fold = text =>
    text
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  function findMatches(query) {
    // all settings whose name or description contains every word
    const words = fold(query).split(/\s+/).filter(Boolean),
      matches = candidate => words.every(word => fold(candidate).includes(word)),
      found = [];
    for (const section of SECTIONS)
      for (const [id, kind, options] of section.rows)
        if (
          !['wannfragt', 'nochaus'].includes(kind) &&
          !(kind === 'addons' && valueOf('addons.an') === false) &&
          (!options?.onlyIf || options.onlyIf(state.values)) &&
          matches(
            [
              settingText(id),
              settingText(id, '.s'),
              tr('r.' + section.id),
              ...(options?.values || []).map(value => settingText(id, '.' + value)),
              kind === 'addons' ? app.addonSearchText() : '',
            ].join(' '),
          )
        )
          found.push([section, id]);
    const experiments = SECTIONS.find(section => section.id === 'versuche');
    for (const entry of app.experimentSearchTexts())
      if (matches(entry.text + ' ' + tr('r.versuche')))
        found.push([experiments, entry.id, entry.name]);
    return found;
  }
  app.views.einstellungen = {
    title: 'seite.einstellungen',
    backTo: 'start',
    build(container, target) {
      this.openSection = SECTIONS.some(section => section.id === target) ? target : null;
      const isWide = app.isWide();
      if (!this.openSection && isWide) this.openSection = 'name';
      this.input = make('input', {
        type: 'search',
        'aria-label': tr('suchen'),
        placeholder: tr('suchen'),
        autocomplete: 'off',
        spellcheck: 'false',
        oninput: () => this.runSearch(),
      });
      this.nav = make(
        'nav',
        { 'aria-label': tr('seite.einstellungen') },
        make('div', { class: 'suche' }, symbol('lupe'), this.input),
        SECTIONS.map(section =>
          make(
            'button',
            { type: 'button', 'data-r': section.id, onclick: () => this.openPart(section.id) },
            symbol(section.icon),
            make('span', {}, tr('r.' + section.id)),
          ),
        ),
        (this.reflexButton = make(
          'button',
          { type: 'button', class: 'leise', onclick: () => app.show('reflexe') },
          symbol('stern'),
          make('span', {}, tr('seite.reflexe')),
        )),
        make(
          'button',
          { type: 'button', class: 'leise', onclick: () => app.show('protokoll') },
          symbol('zeilen'),
          make('span', {}, tr('seite.protokoll')),
        ),
      );
      this.reflexButton.hidden = !state.reflexes.an;
      this.updateAddonEntry();
      this.content = make('div', { class: 'inhalt' });
      this.frame = make('div', { class: 'zwei' }, this.nav, this.content);
      container.append(this.frame);
      if (this.openSection) this.openPart(this.openSection, true);
      else this.frame.classList.add('nurliste');
    },
    openPart(id, quietly) {
      app.cancelWaiting();
      this.openSection = id;
      this.input.value = '';
      this.frame.classList.remove('sucht');
      for (const button of this.nav.querySelectorAll('[data-r]'))
        button.toggleAttribute('aria-current', button.dataset.r === id);
      this.frame.classList.remove('nurliste');
      this.content.replaceChildren(buildSection(id));
      this.content.scrollTop = 0;
      refreshRows('alles');
      if (!quietly) {
        app.rememberPage('einstellungen', id);
        if (!app.isWide()) this.content.querySelector('h1').focus();
      }
      app.updateHeader();
    },
    runSearch() {
      const query = this.input.value.trim();
      if (!query) return this.openPart(this.openSection || 'name');
      const matches = findMatches(query);
      app.cancelWaiting();
      this.frame.classList.add('sucht');
      rows = [];
      refreshRows('alles');
      this.frame.classList.remove('nurliste');
      for (const button of this.nav.querySelectorAll('[data-r]'))
        button.removeAttribute('aria-current');
      this.content.replaceChildren(
        make(
          'section',
          { class: 'rubrik' },
          make('h1', {}, query),
          matches.length
            ? make(
                'div',
                { class: 'karte' },
                matches.map(([section, id, title]) =>
                  make(
                    'button',
                    {
                      type: 'button',
                      class: 'reihe',
                      onclick: () => {
                        this.openPart(section.id);
                        const element =
                          rows.find(row => row.id === id)?.e ||
                          this.content.querySelector(`[data-x="${id}"]`);
                        element?.scrollIntoView({ block: 'center' });
                        element?.classList.add('gefunden');
                        element
                          ?.querySelector('input,button,select')
                          ?.focus({ preventScroll: true });
                      },
                    },
                    make(
                      'span',
                      { class: 'was' },
                      make('b', {}, title || settingText(id)),
                      make('small', {}, tr('r.' + section.id)),
                    ),
                    symbol('rechts'),
                  ),
                ),
              )
            : make('p', { class: 'matt' }, tr('nichts')),
        ),
      );
    },
    // when add-ons are off entirely, they are only listed under "Experiments"
    updateAddonEntry() {
      this.nav.querySelector('[data-r=addons]').hidden = valueOf('addons.an') === false;
    },
    // in a narrow window, go back to the list first
    goUp() {
      if (
        this.openSection === 'addons' &&
        !this.frame.classList.contains('sucht') &&
        !this.frame.classList.contains('nurliste') &&
        window.ADDONS.goBack()
      )
        return true;
      if (this.frame.classList.contains('sucht')) {
        this.input.value = '';
        if (app.isWide()) this.openPart(this.openSection || 'name');
        else {
          this.frame.classList.remove('sucht');
          this.frame.classList.add('nurliste');
          this.content.replaceChildren();
        }
        this.input.focus();
        return true;
      }
      if (!app.isWide() && !this.frame.classList.contains('nurliste')) {
        this.frame.classList.add('nurliste');
        app.cancelWaiting();
        rows = [];
        refreshRows('alles');
        this.nav.querySelector(`[data-r="${this.openSection}"]`)?.focus();
        return true;
      }
      return false;
    },
    refresh(what, ids) {
      if (what === 'einstellungen') this.updateAddonEntry();
      if (what === 'reflexe') {
        this.reflexButton.hidden = !state.reflexes.an;
        return;
      }
      if (
        ['wahl', 'extra'].includes(what) &&
        !this.input.value &&
        !this.frame.classList.contains('nurliste')
      ) {
        const scroll = this.content.scrollTop;
        if (what === 'extra') {
          this.content.replaceChildren(buildSection(this.openSection));
          this.content.scrollTop = scroll;
        }
      }
      refreshRows(what, ids);
    },
    close() {
      app.cancelWaiting();
      rows = [];
      refreshRows('alles');
    },
  };
  Object.assign(app, { controls: CONTROLS, boardPictures, SECTIONS });
})();
