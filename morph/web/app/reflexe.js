// The reflexes: what it can do without thinking. Each reflex has its own line, each dot is one
// action (design_92, no. 3). The data comes from the core (reflexe.Reflexe.fuer_app).
(() => {
  const app = window.APP,
    { make, tr, state, symbol, send, makeButton, makeRoundButton, reducedMotion } = app,
    SVG_NAMESPACE = 'http://www.w3.org/2000/svg',
    WIDTH = 176,
    HEIGHT = 62;
  const formatNumber = value => {
      const number = +value || 0;
      return Number.isInteger(number) || Math.abs(number) >= 100
        ? String(Math.round(number))
        : number.toFixed(1);
    },
    formatDuration = seconds =>
      seconds < 60
        ? tr('rx.sek', { n: Math.round(seconds) })
        : tr('rx.min', { n: (seconds / 60).toFixed(1) });
  const toPlace = ([x, y]) => [
    8 + app.clamp(+x || 0, 0, 1) * (WIDTH - 16),
    8 + app.clamp(+y || 0, 0, 1) * (HEIGHT - 16),
  ];
  // The path of the hand is smooth, a score climbs in steps.
  function linePath(points, inSteps) {
    let path = `M${points[0].map(number => number.toFixed(1))}`;
    for (let i = 0; i < points.length - 1; i++) {
      if (inSteps) {
        path += `L${points[i + 1][0].toFixed(1)} ${points[i][1].toFixed(1)}L${points[i + 1].map(number => number.toFixed(1)).join(' ')}`;
        continue;
      }
      const [before, from, to, after] = [
        points[Math.max(i - 1, 0)],
        points[i],
        points[i + 1],
        points[Math.min(i + 2, points.length - 1)],
      ];
      path += `C${(from[0] + (to[0] - before[0]) / 6).toFixed(1)} ${(from[1] + (to[1] - before[1]) / 6).toFixed(1)} ${(to[0] - (after[0] - from[0]) / 6).toFixed(1)} ${(to[1] - (after[1] - from[1]) / 6).toFixed(1)} ${to.map(number => number.toFixed(1)).join(' ')}`;
    }
    return path;
  }
  const makeSvg = (tag, attributes) => {
    const element = document.createElementNS(SVG_NAMESPACE, tag);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    return element;
  };
  function drawLine(reflex) {
    const points =
        reflex.linie?.length > 1
          ? reflex.linie
          : [
              [0, 0.5, 1],
              [1, 0.5, 1],
            ],
      places = points.map(toPlace),
      picture = makeSvg('svg', {
        class: 'bahn',
        viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
        'aria-hidden': 'true',
      });
    picture.append(
      makeSvg('path', { d: linePath(places, reflex.punkte), pathLength: 100 }),
      ...places.map(([x, y], i) =>
        makeSvg('circle', {
          cx: x.toFixed(1),
          cy: y.toFixed(1),
          r: 4,
          class: points[i][2] ? '' : 'offen',
        }),
      ),
    );
    return picture;
  }
  const describe = reflex => {
    const [total, mastered] = reflex.griffe || [0, 0],
      unit = reflex.einheit || tr('rx.punkte');
    if (reflex.zustand === 'gebrochen')
      return [
        make('small', {}, make('u', {}, tr('rx.gebrochen'))),
        make('small', {}, tr(reflex.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: reflex.gelaufen })),
      ];
    if (reflex.zeigt)
      return [
        make('small', {}, tr('rx.zeigt')),
        make('small', {}, tr(reflex.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: reflex.gelaufen })),
      ];
    if (!reflex.kann)
      return [
        make('small', {}, tr('rx.uebt', { n: reflex.versuche })),
        total
          ? make('small', {}, tr('rx.sitzen', { n: mastered, von: total }))
          : reflex.punkte && make('small', {}, `${formatNumber(reflex.jetzt)} ${unit}`),
      ];
    if (reflex.punkte)
      return [
        make(
          'small',
          {},
          make('u', {}, `${formatNumber(reflex.jetzt)} ${unit}`),
          reflex.zuerst !== reflex.jetzt &&
            ' ' + tr('rx.statt', { was: formatNumber(reflex.zuerst) }),
        ),
        make('small', {}, tr(reflex.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: reflex.gelaufen })),
      ];
    const saved = reflex.gelaufen * ((+reflex.zuerst || 0) - (+reflex.jetzt || 0));
    return [
      make(
        'small',
        {},
        make('u', {}, `${(+reflex.jetzt || 0).toFixed(1)} s`),
        reflex.zuerst > reflex.jetzt + 0.05 &&
          ' ' + tr('rx.statt', { was: `${(+reflex.zuerst).toFixed(1)} s` }),
      ),
      make(
        'small',
        {},
        tr(reflex.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: reflex.gelaufen }),
        saved >= 5 && ', ' + tr('rx.gespart', { was: formatDuration(saved) }),
      ),
    ];
  };
  const act = (action, reflex, newName) =>
    send({
      art: 'tu',
      was: 'reflex',
      tat: action,
      id: reflex.id,
      ...(newName === undefined ? {} : { neu: newName }),
    });
  function animateDot(card, reflex) {
    // A dot runs along the line as a preview of what is about to happen.
    if (reducedMotion) return;
    const path = card.querySelector('path'),
      picture = card.querySelector('svg.bahn'),
      dot = card.querySelector('.punkt'),
      length = path.getTotalLength(),
      scale = picture.clientWidth / WIDTH,
      top = picture.offsetTop + (picture.clientHeight - HEIGHT * scale) / 2;
    dot.animate(
      Array.from({ length: 30 }, (_, i) => {
        const place = path.getPointAtLength((length * i) / 29);
        return {
          transform: `translate(${picture.offsetLeft + place.x * scale - 4.5}px,${top + place.y * scale - 4.5}px) scale(1.3)`,
          opacity: 1,
        };
      }),
      { duration: 700, easing: 'cubic-bezier(.3,0,.2,1)' },
    );
  }
  function makeCard(reflex) {
    const input = make('input', {
      type: 'text',
      class: 'rxname',
      value: reflex.titel,
      maxlength: '60',
      'aria-label': tr('rx.name'),
      title: tr('rx.name'),
      autocomplete: 'off',
      spellcheck: 'false',
      onkeydown: event => {
        if (event.key === 'Enter') input.blur();
        if (event.key === 'Escape') {
          event.preventDefault();
          event.stopPropagation();
          input.value = reflex.titel;
          input.blur();
        }
      },
      onchange: () => {
        const newName = input.value.trim();
        if (!newName) input.value = reflex.titel;
        else if (newName !== reflex.titel) act('umbenennen', reflex, newName);
      },
    });
    const card = make(
      'div',
      {
        class: 'rxkarte' + (reflex.zustand === 'gebrochen' ? ' bruch' : reflex.kann ? '' : ' uebt'),
        role: 'group',
        'aria-label': reflex.titel,
        'data-id': reflex.id,
      },
      drawLine(reflex),
      input,
      ...describe(reflex),
      make(
        'div',
        { class: 'rxtat' },
        reflex.zustand === 'gebrochen'
          ? makeButton(tr('rx.reparieren'), () => act('reparieren', reflex))
          : makeButton(tr(reflex.kann ? 'rx.probieren' : 'rx.weiter'), () => {
              if (reflex.kann) animateDot(card, reflex);
              act(reflex.kann ? 'ausprobieren' : 'ueben', reflex);
            }),
        makeButton(
          tr('rx.vergessen'),
          () => {
            act('vergessen', reflex);
            app.notify(tr('rx.weg', { was: reflex.titel }), {
              text: tr('rueckgaengig'),
              run: () => act('zurueck', reflex),
            });
          },
          { kind: 'matt' },
        ),
      ),
      make('i', { class: 'punkt' }),
    );
    return card;
  }
  app.views.reflexe = {
    title: 'seite.reflexe',
    backTo: 'einstellungen',
    build(container) {
      this.snapshot = '';
      this.list = make('div', { class: 'rxliste' });
      this.emptyNote = make('p', { class: 'matt', hidden: true });
      container.append(
        make(
          'div',
          { class: 'voll rxseite' },
          make('h1', { tabindex: '-1' }, tr('seite.reflexe')),
          make('p', { class: 'matt' }, tr('rx.s')),
          this.emptyNote,
          this.list,
        ),
      );
      this.refresh('reflexe');
    },
    refresh(what) {
      if (what !== 'reflexe' && what !== 'alles') return;
      const list = state.reflexes.liste,
        snapshot = JSON.stringify(list) + app.language();
      if (
        snapshot === this.snapshot ||
        (this.list.contains(document.activeElement) && document.activeElement.matches('input'))
      )
        return;
      this.snapshot = snapshot;
      this.emptyNote.hidden = list.length > 0;
      this.emptyNote.textContent = tr(state.reflexes.an ? 'rx.leer' : 'rx.aus');
      app.keepFocus(this.list, () => this.list.replaceChildren(...list.map(makeCard)));
    },
  };
})();
