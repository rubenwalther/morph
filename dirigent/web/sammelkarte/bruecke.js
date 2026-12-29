// The collection card on the stage: translates between the messages of the main program and the
// look (sammelkarte.js). What is on the card comes ready-made from collection_card.py
// (Collection.data).
// karte with sammlung: {id, art, aktion, sprache, gruppen or eintraege, heraus, gehoert?}. The same
// id again means the same card, now with fewer entries.
// sammlung {id, tu}: posten {ids} (an entry was clicked; ids: what is included now), los {ids},
// weiter {ids}, fertig {anzahl, rueckgaengig, abgebrochen, satz}, zurueck {ids}.
// The card decides nothing and takes no click itself: it reports its buttons through bedienung.js
// like any other, where Morph's own clicks never count. Only the main program knows what is
// included. While the card shows something else, there is no yes.
// The plain card lies invisibly below it, the same size, so that everything that depends on a card
// (obstacles, the figure's place, the input field) works as usual. If this card cannot be drawn,
// the plain one shows the same as text.
let collectionAreas = () => [],
  collectionClick = () => {},
  reportCollectionAreas = () => {}; // reportCollectionAreas is set by bedienung.js
{
  const api = SAMMELKARTE,
    previous = {
      karte: handlers.karte,
      karte_weg: handlers.karte_weg,
      sage: handlers.sage,
      maus: handlers.maus,
    },
    ROW = 'zeile:';
  // AREA_SIZE: at most this much of a button around the mouse. SETTLE_MS: a new button counts only
  // after this. RESULT_MS, RESULT_WITH_UNDO_MS: how long the result stays, without and with "undo".
  const AREA_SIZE = [240, 90],
    SETTLE_MS = 400,
    RESULT_MS = 6000,
    RESULT_WITH_UNDO_MS = 13000,
    STUCK_MS = 90000;
  let currentId = '',
    cardNumber = 0,
    isAsking = false,
    isRunning = false,
    wasReady = false,
    wanted = new Set(),
    resultText = '',
    hideTimer = 0,
    syncTimer = 0,
    wasMoved = false;
  const shownSince = new Map();
  api.isStandalone = false;
  api.onMessage = message => {
    if (message.art !== 'flaechen') return;
    if (isAsking) coverPlainCard();
    reportCollectionAreas();
  };
  const phase = () => api.state().phase,
    isVisible = () => phase() !== 'zu',
    alignToFigure = () => api.moveFigure(figureGoal.x, figureGoal.y, 60 * drawnScale()),
    boxOf = element => {
      const box = element && element.getBoundingClientRect();
      return box && box.width ? box : null;
    };
  const dismiss = () => {
      clearTimeout(hideTimer);
      clearTimeout(syncTimer);
      currentId = resultText = '';
      isRunning = false;
      api.hide();
    },
    hideAfter = delay => {
      clearTimeout(hideTimer);
      hideTimer = setTimeout(hideUnlessHovered, delay);
    };
  // Not while the mouse is on it.
  function hideUnlessHovered() {
    const box = boxOf(document.querySelector('.sk-pille.sk-da'));
    if (
      box &&
      pointer.x > box.left - 20 &&
      pointer.x < box.right + 20 &&
      pointer.y > box.top - 20 &&
      pointer.y < box.bottom + 20
    )
      hideAfter(2000);
    else dismiss();
  }
  function coverPlainCard() {
    const box = boxOf(document.querySelector('.sk-karte')),
      position = placements.get(card);
    if (!box) return;
    Object.assign(card.style, {
      left: box.left + 'px',
      top: box.top + 'px',
      width: box.width + 'px',
      height: box.height + 'px',
    });
    wasMoved = true;
    position.x = position.targetX = box.left;
    position.y = position.targetY = box.top;
    position.width = box.width;
    position.height = box.height;
    position.vx = position.vy = 0;
  }
  const previousPlace = placeBeside;
  placeBeside = (element, instantly) => {
    if (element === card && isAsking) coverPlainCard();
    else previousPlace(element, instantly);
  };
  let alignFrame = 0;
  const previousFly = flyTo;
  flyTo = (x, y, edge) => {
    previousFly(x, y, edge);
    if (isVisible() && !alignFrame)
      alignFrame = requestAnimationFrame(() => {
        alignFrame = 0;
        if (isVisible()) alignToFigure();
      });
  };
  const previousObstacles = obstacles;
  // The speech bubble must not cover the result.
  obstacles = () =>
    previousObstacles().concat(
      isAsking || !isVisible()
        ? []
        : [...document.querySelectorAll('.sk-karte.sk-da,.sk-pille.sk-da')].map(element =>
            element.getBoundingClientRect(),
          ),
    );

  function showCard(message, collection) {
    const all = (collection.eintraege || collection.gruppen.flatMap(group => group.eintraege)).map(
        entry => String(entry.id),
      ),
      excluded = (collection.heraus || []).map(String),
      isNew = collection.id !== currentId || !['fragt', 'gehoert'].includes(phase());
    if (isNew) {
      dismiss();
      alignToFigure();
      api.show({
        id: collection.id,
        art: collection.art,
        aktion: collection.aktion,
        sprache: collection.sprache,
        unter: message.ziel,
        tasten: { ja: (message.kurz || {}).ja || '', nein: (message.kurz || {}).nein || 'Esc' },
        sagen: collection.sagen || false,
        ...(collection.gruppen
          ? { gruppen: collection.gruppen }
          : { eintraege: collection.eintraege }),
      });
      currentId = collection.id;
      wasReady = false;
      shownSince.clear();
    }
    wanted = new Set(all.filter(entry => !excluded.includes(entry)));
    const included = new Set(api.state().ids),
      newlyExcluded = excluded.filter(entry => included.has(entry));
    if (collection.gehoert || newlyExcluded.length)
      api.exclude(newlyExcluded, collection.gehoert || '', { startsSoon: !!message.sekunden });
    // time to think it over: "One moment", which "Stop" interrupts
    else if (message.sekunden) api.click('ja');
    api.setNote(message.warum || '');
    if (!isNew && !message.sekunden) synchronise();
  }
  // Does the card show what the main program knows? If not, synchronise() catches up.
  const isInSync = () => {
    const shown = api.state().ids;
    return shown.length === wanted.size && shown.every(entry => wanted.has(entry));
  };
  function synchronise() {
    clearTimeout(syncTimer);
    if (!['fragt', 'gehoert'].includes(phase()) || isInSync()) return;
    const shown = new Set(api.state().ids);
    for (const entry of shown) if (!wanted.has(entry)) api.click(ROW + entry);
    for (const entry of wanted) if (!shown.has(entry)) api.click(ROW + entry);
    if (!isInSync())
      syncTimer = setTimeout(() => {
        synchronise();
        reportCollectionAreas();
      }, 120);
  }

  handlers.karte = message => {
    const collection = message.sammlung;
    isAsking = !!collection;
    cardNumber = message.karte || 0;
    if (collection) {
      card.classList.add('sammlung');
      previous.karte({ ...message, ziel: '', inhalt: '', hinweis: '' });
      // Then the plain card shows the same as text.
      try {
        showCard(message, collection);
        coverPlainCard();
        return;
      } catch (error) {
        console.error('Sammelkarte: ' + (error && error.name));
        isAsking = false;
      }
    }
    dismiss();
    restorePlainCard();
    previous.karte(message);
  };
  function restorePlainCard() {
    card.classList.remove('sammlung');
    if (wasMoved) {
      wasMoved = false;
      card.style.width = card.style.height = '';
    }
  }
  // After a yes it stays until the work is done.
  handlers.karte_weg = message => {
    isAsking = false;
    cardNumber = 0;
    previous.karte_weg(message);
    if (!isRunning) dismiss();
  };
  handlers.sammlung = message => {
    if (!currentId || message.id !== currentId) return;
    const ids = (message.ids || []).map(String);
    if (message.tu === 'posten') {
      wanted = new Set(ids);
      synchronise();
      reportCollectionAreas();
    } else if (message.tu === 'los') {
      isRunning = true;
      hideAfter(STUCK_MS);
      api.start(ids);
    } else if (message.tu === 'zurueck') {
      hideAfter(RESULT_MS);
      api.undo(ids);
    } else if (!isRunning) return;
    else if (message.tu === 'weiter') {
      hideAfter(STUCK_MS);
      api.progress(ids);
    } else if (message.tu === 'fertig') {
      resultText = message.satz || '';
      api.finish({
        anzahl: message.anzahl,
        rueckgaengig: message.rueckgaengig,
        abgebrochen: message.abgebrochen,
      });
      hideAfter(message.rueckgaengig ? RESULT_WITH_UNDO_MS : RESULT_MS);
    }
  };
  // Exactly this is already shown beside the figure.
  handlers.sage = message => {
    if (
      resultText &&
      message.text === resultText &&
      !message.rot &&
      ['laeuft', 'fertig'].includes(phase())
    )
      return;
    previous.sage(message);
  };
  handlers.maus = message => {
    previous.maus(message);
    if (isVisible()) api.pointAt(pointer.x, pointer.y);
  };

  const areaNearMouse = area => {
    const narrow = (start, length, mouse, size) =>
        length <= size
          ? [start, start + length]
          : (from => [from, from + size])(clamp(mouse - size / 2, start, start + length - size)),
      [left, right] = narrow(area.x, area.width, pointer.x, AREA_SIZE[0]),
      [top, bottom] = narrow(area.y, area.height, pointer.y, AREA_SIZE[1]);
    return [left, top, right, bottom];
  };
  collectionAreas = isBlind => {
    if (!isVisible()) return [];
    const state = api.state(),
      now = performance.now(),
      areas = [],
      present = new Set();
    wasReady = wasReady || state.isReady;
    const add = (action, area) => {
      // A row or a group counts only where the mouse is: all of them together would be too many for
      // the stage (controls.py limits the sum of the areas).
      if (
        ['posten', 'sammel'].includes(action.was) &&
        !(
          wasReady &&
          pointer.x >= area.x &&
          pointer.x < area.x + area.width &&
          pointer.y >= area.y &&
          pointer.y < area.y + area.height
        )
      )
        return;
      const key = action.was + (action.id || '');
      present.add(key);
      if (!shownSince.has(key)) shownSince.set(key, now);
      areas.push({
        tue: action,
        k: areaNearMouse(area),
        in: isBlind
          ? 9999
          : ['zurueck', 'halt'].includes(action.was)
            ? Math.max(0, Math.round(SETTLE_MS - (now - shownSince.get(key))))
            : 0,
      });
    };
    for (const area of api.clickAreas()) {
      if (area.was === 'ja') {
        if (isAsking && cardNumber && isInSync()) add({ was: 'ja', karte: cardNumber }, area);
      } else if (area.was === 'nein' || (area.was === 'anhalten' && isAsking))
        add({ was: 'nein', karte: cardNumber }, area);
      else if (area.was === 'anhalten') add({ was: 'halt' }, area);
      else if (area.was === 'rueckgaengig') add({ was: 'zurueck' }, area);
      else if (area.was.startsWith(ROW))
        add({ was: 'posten', id: area.was.slice(ROW.length), karte: cardNumber }, area);
      else add({ was: 'sammel', id: area.was }, area);
    }
    // If the card has just moved because something was unfolded, the yes does not count for a
    // moment. A click on it must not land in the window below.
    if (isAsking && wasReady)
      for (const button of document.querySelectorAll('.sk-knoepfe button')) {
        const box = button.getBoundingClientRect();
        add(
          { was: 'sammel', id: 'nichts' },
          { x: box.left, y: box.top, width: box.width, height: box.height },
        );
      }
    for (const key of shownSince.keys()) if (!present.has(key)) shownSince.delete(key);
    return areas;
  };
  collectionClick = action => {
    if (!isVisible()) return;
    if (action.was === 'sammel') api.click(action.id);
    else if (action.was === 'zurueck') api.click('rueckgaengig');
    else if (action.was === 'halt' && !isAsking) api.click('anhalten');
  };
}
