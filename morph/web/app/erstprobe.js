// The very first start: three steps to click through before anyone has to speak. The state comes
// from the core (first_try.py, message "erstprobe"); this page shows it and decides nothing itself.
// Every click goes out as { art: 'tu', was: 'erstprobe', tat, wert }. The level meter next to the
// microphone uses "pegel", as in the settings.
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeButton } = app,
    STEP_ORDER = ['mikrofon', 'sprechen', 'stimme'];
  const EMPTY = {
    schritt: '',
    stand: {},
    hoert: false,
    laedt: null,
    grund: '',
    arbeitet: false,
    bilder: '',
    gehoert: '',
    dauer: 0,
    langsam: false,
    kleinstes: false,
    kleiner: null,
    vorher: 0,
    taste: false,
    denkt: false,
    spielt: false,
    gespielt: false,
    denken: false,
    haltung: 'laedt',
  };
  const readStatus = () => ({ ...EMPTY, ...state.firstTry }),
    click = (action, value = '') => send({ art: 'tu', was: 'erstprobe', tat: action, wert: value });
  const textButton = (label, onClick) =>
      make('button', { type: 'button', class: 'wort', onclick: onClick }, label),
    formatSeconds = seconds => String(seconds).replace('.', app.language() === 'en' ? '.' : ',');
  let isMetering = false;
  const setMetering = on => {
    if (on !== isMetering) {
      isMetering = on;
      send({ art: 'tu', was: 'pegel', an: on });
    }
  };
  // Only rebuild when the content changes, otherwise a click at that very moment would be lost.
  const rebuildIfChanged = (place, snapshot, build) => {
    const key = JSON.stringify(snapshot) + app.appliedWording;
    if (place.snapshot !== key) {
      place.snapshot = key;
      app.keepFocus(place, () => place.replaceChildren(...[build()].flat().filter(Boolean)));
    }
  };

  // The download progress; no numbers until they are known
  const makeLoadingBar = () => {
    const fill = make('i'),
      bar = make(
        'div',
        { class: 'balken', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100' },
        fill,
      ),
      text = make('small', { 'aria-live': 'off' }),
      choices = make('div', { class: 'nebenbei' });
    return {
      element: make('div', { class: 'laden' }, bar, text, choices),
      refresh(status, offerVoice) {
        const loading = status.laedt || {},
          share = loading.von ? Math.min(loading.mb / loading.von, 1) : 0,
          isOpening = !loading.neu || share >= 1;
        bar.hidden = !loading.neu || !!loading.fehler;
        fill.style.width = Math.round(share * 100) + '%';
        bar.setAttribute('aria-valuenow', Math.round(share * 100));
        text.textContent = loading.fehler
          ? tr('p.laedt.netz')
          : isOpening
            ? tr('p.laedt.oeffnet')
            : tr('p.laedt.mb', { mb: loading.mb, von: loading.von });
        rebuildIfChanged(choices, [!!loading.fehler, offerVoice], () => [
          loading.fehler
            ? makeButton(tr('p.laedt.nochmals'), () => click('nochmals'), { kind: 'voll' })
            : null,
          offerVoice && textButton(tr('p.laedt.stimme'), () => click('geh', 'stimme')),
        ]);
      },
    };
  };
  const isWaiting = status =>
      !status.hoert && !['kein_mikrofon', 'gesperrt'].includes(status.grund),
    hasNoMic = status => ['kein_mikrofon', 'gesperrt'].includes(status.grund);
  const windowsSettingsButton = () =>
    makeButton(tr('s.hallo.einstellung'), () => click('einstellung'));

  const STEPS = {
    mikrofon: {
      title: status =>
        hasNoMic(status)
          ? tr('p.' + status.grund)
          : isWaiting(status)
            ? tr('p.laedt')
            : tr(status.stand.mikrofon === 'gut' ? 'p.mikrofon.gut' : 'p.mikrofon'),
      sentence: status =>
        hasNoMic(status)
          ? tr('p.' + status.grund + '.s')
          : isWaiting(status)
            ? tr(status.laedt?.neu ? 'p.laedt.s' : 'p.laedt.s.da')
            : status.grund === 'still'
              ? tr('p.still')
              : status.stand.mikrofon === 'gut'
                ? tr('p.mikrofon.gut.s')
                : tr('p.mikrofon.s'),
      build() {
        this.loading = makeLoadingBar();
        this.micControl = app.controls.mikrofon('ohr.mikrofon');
        this.choices = make('div', { class: 'nebenbei' });
        return [this.loading.element, this.micControl.element, this.choices];
      },
      refresh(status, what) {
        const waits = isWaiting(status);
        this.loading.element.hidden = !waits;
        this.micControl.element.hidden = waits || status.grund === 'gesperrt';
        this.loading.refresh(status, status.stand.stimme !== 'gut');
        this.micControl.refresh(what);
        setMetering(!waits && !hasNoMic(status));
        rebuildIfChanged(this.choices, [status.grund], () =>
          status.grund === 'still' || status.grund === 'gesperrt' ? windowsSettingsButton() : null,
        );
      },
      close() {
        setMetering(false);
      },
    },
    sprechen: {
      title: status =>
        hasNoMic(status)
          ? tr('p.' + status.grund)
          : isWaiting(status)
            ? tr('p.sprechen.laedt')
            : status.taste
              ? tr('s.hallo.hoert')
              : status.denkt
                ? tr('p.sprechen.denkt')
                : status.gehoert
                  ? tr('p.sprechen.gut')
                  : status.arbeitet
                    ? tr('p.arbeitet')
                    : ['stumm', 'undeutlich'].includes(status.grund)
                      ? tr('s.hallo.stumm')
                      : tr(status.vorher ? 'p.sprechen.wieder' : 'p.sprechen'),
      sentence: status =>
        hasNoMic(status)
          ? tr('p.' + status.grund + '.s')
          : isWaiting(status)
            ? tr(status.laedt?.neu ? 'p.laedt.s' : 'p.laedt.s.da')
            : status.taste
              ? tr('p.sprechen.loslassen')
              : status.denkt || status.gehoert
                ? ''
                : status.arbeitet
                  ? tr('p.arbeitet.s')
                  : status.grund
                    ? tr('p.' + status.grund)
                    : tr('p.sprechen.s'),
      build() {
        this.loading = makeLoadingBar();
        this.keyboard = make('div');
        this.heardText = make('p', { class: 'gehoert', 'aria-live': 'polite' });
        this.duration = make('p', { class: 'nachsatz' });
        this.advice = make('div', { class: 'rat' });
        this.keyControl = app.controls.taste('tasten.sprechen');
        this.choices = make('div', { class: 'nebenbei' });
        return [
          this.loading.element,
          this.keyboard,
          this.heardText,
          this.duration,
          this.advice,
          this.keyControl.element,
          this.choices,
        ];
      },
      refresh(status) {
        const waits = isWaiting(status),
          hasSentence = !!status.gehoert && !status.taste && !status.denkt,
          isSwitching = status.hoert && !!status.laedt,
          isOffline = status.grund === 'netz';
        this.loading.element.hidden = !waits && !isSwitching;
        this.loading.refresh(status, waits && status.stand.stimme !== 'gut');
        rebuildIfChanged(
          this.keyboard,
          [app.talkKeyId(), waits || hasSentence || hasNoMic(status)],
          () => (waits || hasSentence || hasNoMic(status) ? null : app.drawKeyboard()),
        );
        this.keyboard.firstChild?.classList.toggle('gedrueckt', status.taste);
        this.keyboard.hidden = !this.keyboard.firstChild;
        this.heardText.hidden = this.duration.hidden = !hasSentence;
        this.heardText.textContent = hasSentence ? app.quote(status.gehoert) : '';
        this.duration.textContent = hasSentence
          ? tr(status.vorher ? 'p.sprechen.zeit.vorher' : 'p.sprechen.zeit', {
              s: formatSeconds(status.dauer),
              vorher: formatSeconds(status.vorher),
            })
          : '';
        rebuildIfChanged(
          this.advice,
          [
            hasSentence && !isSwitching && status.kleiner,
            hasSentence && status.langsam && status.kleinstes,
            isOffline,
          ],
          () =>
            hasSentence && !isSwitching && status.kleiner
              ? [
                  make(
                    'p',
                    {},
                    isOffline
                      ? tr('p.netz')
                      : tr(status.kleiner.neu ? 'p.kleiner.neu' : 'p.kleiner', {
                          mb: status.kleiner.mb,
                        }),
                  ),
                  make(
                    'div',
                    { class: 'nebenbei' },
                    makeButton(
                      tr(isOffline ? 'p.laedt.nochmals' : 'p.kleiner.ja'),
                      () => click('kleiner'),
                      {
                        kind: 'voll',
                      },
                    ),
                    makeButton(tr('p.kleiner.nein'), () => click('so_lassen')),
                  ),
                ]
              : hasSentence && status.langsam && status.kleinstes
                ? make('p', {}, tr('p.kleinstes'))
                : null,
        );
        this.advice.hidden = !this.advice.firstChild;
        this.keyControl.element.hidden = status.grund !== 'keine_taste' && !state.talkKey.wartet;
        this.keyControl.refresh();
        const isChoosing = !!state.talkKey.wartet,
          canTalk = !waits && !isChoosing && !status.taste && !status.denkt && !status.grund;
        rebuildIfChanged(this.choices, [hasSentence, waits, status.grund, canTalk], () =>
          hasSentence
            ? textButton(tr('nochmal'), () => click('nochmals'))
            : status.grund === 'gesperrt'
              ? windowsSettingsButton()
              : ['stumm', 'undeutlich'].includes(status.grund)
                ? makeButton(tr('p.zum_mikrofon'), () => click('geh', 'mikrofon'))
                : canTalk
                  ? textButton(tr('s.hallo.taste'), () => {
                      state.talkKey = { ...state.talkKey, wartet: true };
                      send({ art: 'tu', was: 'taste_waehlen', an: true });
                      app.refresh('taste');
                    })
                  : null,
        );
      },
      close() {
        if (state.talkKey.wartet) app.cancelWaiting();
      },
    },
    stimme: {
      title: status =>
        tr(
          status.spielt
            ? 'p.stimme.spielt'
            : status.gespielt
              ? 'p.stimme.frage'
              : status.stand.stimme === 'gut'
                ? 'p.stimme.gut'
                : 'p.stimme',
        ),
      sentence: status =>
        ['nicht_gehoert', 'stimme_aus', 'hier_nicht'].includes(status.grund)
          ? tr('p.' + status.grund)
          : status.spielt || status.gespielt
            ? ''
            : tr('p.stimme.s'),
      build() {
        this.heardText = make('p', { class: 'gehoert', 'aria-live': 'polite' });
        this.choices = make('div', { class: 'nebenbei' });
        this.wave = make(
          'div',
          { class: 'welle', 'aria-hidden': 'true' },
          [6, 12, 20, 14, 18, 9, 15, 7].map((height, i) =>
            make('i', { stil: { '--h': height + 'px', '--i': i } }),
          ),
        );
        return [this.heardText, this.choices, this.wave];
      },
      refresh(status) {
        this.wave.hidden = !status.spielt;
        this.heardText.hidden = !status.gehoert;
        this.heardText.textContent = status.gehoert ? app.quote(status.gehoert) : '';
        rebuildIfChanged(this.choices, [status.spielt, status.gespielt], () =>
          status.spielt
            ? makeButton(tr('genug'), () => click('hoeren'), { icon: 'stopp' })
            : status.gespielt
              ? [
                  makeButton(tr('p.ja'), () => click('ja'), { kind: 'voll' }),
                  makeButton(tr('p.nein'), () => click('nein')),
                  textButton(tr('nochmal'), () => click('hoeren')),
                ]
              : makeButton(tr('anhoeren'), () => click('hoeren'), { kind: 'voll', icon: 'spiel' }),
        );
      },
    },
    fertig: {
      title: status =>
        tr(STEP_ORDER.every(step => status.stand[step] === 'gut') ? 'p.fertig.alles' : 'p.fertig'),
      sentence: status => tr(status.denken ? 'p.fertig.denken' : 'p.fertig.s'),
      build() {
        this.summary = make('div', { class: 'karte' });
        this.talkButton = make(
          'button',
          { type: 'button', class: 'wahl', onclick: () => click('kennenlernen') },
          make(
            'span',
            { class: 'was' },
            make('b', {}, tr('p.kennen')),
            make('small', {}, tr('p.kennen.s')),
          ),
          symbol('rechts'),
        );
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
          { class: 'wohin' },
          make('p', { class: 'nachsatz' }, tr('s.auftrag.bilder')),
          this.earlyLabel,
        );
        return [this.summary, this.pictureNote, this.talkButton];
      },
      // Says where the pictures go before the first task. The switch only exists if a picture is
      // sent while the user is still speaking, as in the conversation (einrichten.js, auftrag).
      refresh(status) {
        this.pictureNote.hidden = !status.bilder;
        this.earlyLabel.hidden =
          status.bilder !== 'frueh' || app.valueOf('gehirn.vorausdenken') === undefined;
        this.earlySwitch.checked = app.valueOf('gehirn.vorausdenken') !== false;
        rebuildIfChanged(this.summary, status.stand, () =>
          STEP_ORDER.map(step => {
            const isDone = status.stand[step] === 'gut';
            return make(
              'div',
              { class: 'reihe' },
              make('span', { class: 'kreis' + (isDone ? ' an' : '') }, symbol('haken')),
              make(
                'span',
                { class: 'was' },
                make('b', {}, tr('p.' + step + '.kurz')),
                isDone ? null : make('small', {}, tr('p.uebersprungen')),
              ),
              textButton(tr(isDone ? 'nochmal' : 'p.jetzt'), () => click('geh', step)),
            );
          }),
        );
      },
    },
  };

  // a nervous double click on "Next" must not skip a step
  const singleClick = action => event => {
    if (!(event?.detail > 1)) action();
  };
  app.views.erstprobe = {
    title: 'seite.erstprobe',
    hasOwnLayout: true,
    isTopLevel: () => true,
    build(container) {
      this.heading = make('h1', { tabindex: '-1', 'aria-live': 'polite' });
      this.sentence = make('p', { class: 'zeile', 'aria-live': 'polite' });
      this.content = make('div');
      this.stepList = make('ol', { class: 'dreier' });
      this.position = make('span', {});
      this.laterButton = make('button', {
        type: 'button',
        class: 'leise',
        onclick: singleClick(() => click('spaeter')),
      });
      this.skipButton = make('button', {
        type: 'button',
        class: 'leise',
        onclick: singleClick(() => click('weiter')),
      });
      this.nextButton = makeButton(
        ' ',
        singleClick(() => click('weiter')),
        { kind: 'voll' },
      );
      this.step = null;
      this.shownStep = '';
      container.append(
        (this.frame = make(
          'div',
          { class: 'gespraech drei' },
          make('div', { class: 'links' }, this.stepList, this.heading, this.sentence, this.content),
          app.placeFigure(440),
          make(
            'footer',
            {},
            this.position,
            this.laterButton,
            make('span', { class: 'platz' }),
            this.skipButton,
            this.nextButton,
          ),
        )),
      );
      if (STEPS[readStatus().schritt]) this.refresh('erstprobe');
      else {
        this.heading.textContent = tr('start.laedt');
        for (const element of [this.sentence, this.laterButton, this.skipButton, this.nextButton])
          element.hidden = true;
        setTimeout(
          () => {
            if (this.frame.isConnected && !STEPS[readStatus().schritt]) app.show('start');
          },
          state.firstTry.schritt === '' ? 0 : 2500,
        );
      }
    },
    setStep(name) {
      this.step?.close?.();
      this.shownStep = name;
      this.step = STEPS[name];
      this.frame.dataset.schritt = name;
      this.content.className = 'probe p-' + name;
      this.content.replaceChildren(...this.step.build());
    },
    rebuild() {
      if (!this.step) return;
      this.stepList.snapshot = '';
      this.setStep(this.shownStep);
      this.refresh('alles');
    },
    refresh(what) {
      const status = readStatus();
      if (state.firstTry.schritt === '') return app.show('start');
      if (!STEPS[status.schritt]) return;
      const isNewStep = status.schritt !== this.shownStep,
        isFirst = !this.shownStep;
      if (isNewStep) this.setStep(status.schritt);
      this.step.refresh(status, what);
      const title = this.step.title(status),
        sentence = this.step.sentence(status),
        isLast = status.schritt === 'fertig',
        canGoOn =
          isLast ||
          (status.stand[status.schritt] === 'gut' &&
            !status.taste &&
            !status.denkt &&
            !status.spielt &&
            !(status.kleiner && status.gehoert));
      if (this.heading.textContent !== title) this.heading.textContent = title;
      if (this.sentence.textContent !== sentence) this.sentence.textContent = sentence;
      this.sentence.hidden = !sentence;
      this.stepList.hidden = isLast;
      rebuildIfChanged(this.stepList, [status.schritt, status.stand], () =>
        STEP_ORDER.map((step, i) => {
          const isDone = status.stand[step] === 'gut';
          return make(
            'li',
            {},
            make(
              'button',
              {
                type: 'button',
                class: (isDone ? 'gut' : '') + (step === status.schritt ? ' hier' : ''),
                'aria-current': step === status.schritt ? 'step' : null,
                onclick: () => click('geh', step),
              },
              make('span', { class: 'nr' }, isDone ? symbol('haken') : String(i + 1)),
              tr('p.' + step + '.kurz'),
            ),
          );
        }),
      );
      this.position.textContent = isLast
        ? ''
        : tr('p.schritt', { n: STEP_ORDER.indexOf(status.schritt) + 1 });
      this.laterButton.textContent = tr('s.spaeter');
      this.laterButton.hidden = isLast;
      this.skipButton.textContent = tr('ueberspringen');
      this.skipButton.hidden = canGoOn;
      const wasShown = !this.nextButton.hidden;
      this.nextButton.hidden = !canGoOn;
      this.nextButton.lastChild.textContent = tr(isLast && !status.denken ? 'fertig' : 'weiter');
      state.pose = status.haltung;
      app.updateFigure(state.pose);
      if (isNewStep) {
        app.updateHeader();
        this.heading.focus({ preventScroll: true });
      }
      if (
        canGoOn &&
        (!wasShown || isNewStep) &&
        !isLast &&
        [this.heading, document.body].includes(document.activeElement)
      )
        this.nextButton.focus({ preventScroll: true });
      if (isFirst) click('da');
    },
    close() {
      this.step?.close?.();
      if (state.firstTry.schritt) click('weg');
      this.step = null;
      this.shownStep = '';
      state.pose = '';
      app.updateFigure();
    },
  };
  // While the window is closed the steps wait. When it opens again the core sends the state once
  // more.
  document.addEventListener('visibilitychange', () => {
    const view = app.views.erstprobe;
    if (view.step && view.frame.isConnected) click(document.hidden ? 'fort' : 'da');
  });
})();
