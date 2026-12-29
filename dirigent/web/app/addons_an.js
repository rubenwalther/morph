// Connects the add-ons area (addons.js, addons.css) to the window and the core. The core reports
// the available add-ons (addons.for_page), so a new folder in dirigent/addons/ shows up by
// itself. The page never loads add-on code, only its picture. "Preview" runs it where it belongs,
// on the screen, while the window moves out of the way (app.py).
(() => {
  const app = window.APP,
    addons = window.ADDONS,
    { make, tr, state, send, makeButton, valueOf, change } = app;
  state.addons = null;
  state.runningAddon = '';
  const inLanguage = wording => (wording && (wording[app.language()] || wording.de)) || '',
    request = (id, action, slider = '', value = 0) =>
      send({ art: 'tu', was: 'addon', id, tat: action, regler: slider, wert: value });
  addons.report = message =>
    message.art === 'schalter'
      ? request(message.id, message.an ? 'an' : 'aus')
      : message.art === 'regler'
        ? request(message.id, 'regler', message.regler, message.wert)
        : request(message.id, message.art === 'stopp' ? 'stopp' : 'ansehen');
  const allAddons = () => state.addons || [],
    shownAddons = () =>
      allAddons().map(addon => ({
        ...addon,
        satz: addon.geht ? addon.satz : { de: tr('add.ohne'), en: tr('add.ohne') },
      }));
  const onById = list => Object.fromEntries(list.map(addon => [addon.id, !!addon.an])),
    failedById = list => Object.fromEntries(list.map(addon => [addon.id, !!addon.kaputt])),
    valuesById = list =>
      Object.fromEntries(
        list.map(addon => [
          addon.id,
          Object.fromEntries(addon.regler.map(slider => [slider.id, slider.wert])),
        ]),
      );
  const changedEntries = (next, previous) =>
    Object.fromEntries(
      Object.entries(next).filter(
        ([key, value]) => JSON.stringify(value) !== JSON.stringify(previous?.[key]),
      ),
    ); // only send changes: every entry counts as the answer to a click
  app.controls.addons = () => {
    const element = make('div', { class: 'addons' });
    let builtFor = '',
      shown = null;
    const refresh = () => {
      const isOff = valueOf('addons.an') === false,
        list = allAddons(),
        snapshot = JSON.stringify([
          isOff,
          app.language(),
          valueOf('anrede'),
          state.addons &&
            shownAddons().map(({ an: on, kaputt: failed, regler: sliders, ...rest }) => [
              rest,
              sliders.map(({ wert: _, ...rest }) => rest),
            ]),
        ]);
      if (isOff) {
        if (snapshot !== builtFor)
          element.replaceChildren(
            make('h1', { tabindex: '-1' }, tr('r.addons')),
            make('p', { class: 'matt' }, tr('r.addons.s')),
            make(
              'div',
              { class: 'karte' },
              make(
                'div',
                { class: 'reihe' },
                make(
                  'div',
                  { class: 'was' },
                  make('b', {}, tr('add.ganzaus')),
                  make('small', {}, tr('add.ganzaus.s')),
                ),
                makeButton(tr('add.ein'), () => change('addons.an', true)),
              ),
            ),
          );
        builtFor = snapshot;
        shown = null;
        return;
      }
      const current = {
        an: onById(list),
        werte: valuesById(list),
        fehler: failedById(list),
        laeuft: state.runningAddon,
      };
      if (!shown)
        addons.show(element, { liste: shownAddons(), sprache: app.language(), ...current });
      else {
        const changedValues = Object.fromEntries(
          Object.entries(current.werte)
            .map(([id, values]) => [id, changedEntries(values, shown.werte[id])])
            .filter(([, values]) => Object.keys(values).length),
        );
        addons.update({
          ...(snapshot !== builtFor ? { liste: shownAddons(), sprache: app.language() } : {}),
          an: changedEntries(current.an, shown.an),
          werte: changedValues,
          fehler: changedEntries(current.fehler, shown.fehler),
          ...(current.laeuft !== shown.laeuft ? { laeuft: current.laeuft } : {}),
        });
      }
      builtFor = snapshot;
      shown = current;
    };
    return { element, refresh };
  };
  app.addonSearchText = () =>
    allAddons()
      .map(a => [inLanguage(a.name), inLanguage(a.satz)].join(' '))
      .join(' ');
})();
