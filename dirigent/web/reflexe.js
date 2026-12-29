// Reflexes on the stage (dirigent/reflexes.py): practising, mastering, running. Only show, never
// decide. Everything arrives in one message "reflex" with was:
// uebt {titel, nr, form: griffe or punkte, griffe: [names], ziel, hoechstens, davor: [{sekunden,
// punkte, griffe, kurve}], worte, meidet}: an attempt begins. If the program counts nothing while
// practising (punkte null), the card shows the actions (haende) or hits: as a line, and per attempt
// how many there were every second (reflex_signs.py).
// stand {sekunden, punkte, haende, griffe: [0 it fits, otherwise how far off, null not yet its
// turn]}: on the way, while practising and while running.
// versuch {sekunden, punkte, griffe, kurve, verloren}: the attempt is over, now with the exact
// numbers. verloren (also in davor): it ended early. Then that is what is shown, and its time
// counts nowhere.
// kann {titel, worte}: mastered, a star, then quiet.
// laeuft {titel, worte, meidet, spaet}, hand {x, y}, ende {wie, gut, worte}, weg. spaet: the pill
// with "stop" only comes after so many milliseconds, at the start there is only the small star.
// Star and strokes are always where the hand reaches, while practising as while running, and even
// if the figure is not there: then they come from the edge in which it hides. What could not be
// seen is reported by "ZEICHEN:".
// And "sternchen": a reflex is starting. The same picture as in the add-on reflex
// (dirigent/addons/reflex), drawn here because it has to be there at once.
// The design: a single line, every point is one step. Filled means it fits, otherwise the stroke
// shows how far off. In a game the line shows how far it got.
{
  const addElement = (tag, id, parent, className) => {
    const element =
      tag === 'svg' || ['path', 'g', 'circle', 'line'].includes(tag)
        ? document.createElementNS(NS, tag)
        : document.createElement(tag);
    if (id) element.id = id;
    if (className) element.setAttribute('class', className);
    parent?.append(element);
    return element;
  };
  const practiceCard = addElement('div', 'rx-uebt', document.body, 'rx weg'),
    header = addElement('header', '', practiceCard),
    titleBox = addElement('span', '', header),
    title = addElement('b', '', titleBox),
    attemptLabel = addElement('small', '', titleBox),
    measure = addElement('span', 'rx-mass', header),
    purpose = addElement('small', '', header),
    chart = addElement('svg', 'rx-bahnen', practiceCard),
    sentence = addElement('p', '', practiceCard),
    bars = addElement('div', 'rx-zeiten', practiceCard);
  chart.setAttribute('viewBox', '0 0 290 84');
  practiceCard.setAttribute('role', 'status');
  const pill = addElement('div', 'rx-pille', document.body, 'rx weg'),
    pillText = addElement('span', '', pill),
    pillName = addElement('b', '', pillText),
    pillStatus = addElement('small', '', pillText),
    stopButton = addElement('div', '', pill, 'stopp');
  pill.setAttribute('role', 'status');
  stopButton.dataset.tue = JSON.stringify({ was: 'halt' });
  const canvas = addElement('canvas', 'rx-faden', document.body),
    ctx = canvas.getContext('2d');
  canvas.setAttribute('aria-hidden', 'true');
  const CHART_WIDTH = 290,
    CHART_HEIGHT = 84,
    MIN_BARS = 5,
    OLD_LINES = 5;
  let currentReflex = null,
    attempts = [],
    current = null,
    gameArea = null,
    timer = 0,
    isRunning = false,
    isPractising = false;
  const fillIn = (text, values) =>
      String(text || '').replace(/\{(\w+)\}/g, (_, key) => values[key] ?? ''),
    formatNumber = value =>
      value === null || value === undefined
        ? ''
        : Math.abs(value) >= 100 || Number.isInteger(value)
          ? String(Math.round(value))
          : value.toFixed(1);

  // Where to: never over the area in which it plays as long as there is space next to it. If there
  // is not enough, the card stands on the other screen (dirigent/reflex_card.py); if there is none,
  // a narrow line stays in the corner in which the least moves, and the card only comes between two
  // rounds or below the mouse. If the user dragged it somewhere, it stands there.
  const GAME_GAP = 10,
    MARGIN = 12,
    TASKBAR_HEIGHT = 52,
    AFTER_ROUND_MS = 6000,
    // Distance to the game and to the edge; the taskbar is at the bottom; how long the card stands
    // after a round if the next one does not start at once.
    PAUSE_MS = 700;
  let isCardElsewhere = false,
    isNarrow = false,
    calmCorner = '',
    userSpot = null,
    isUnfolded = false,
    fixedSpots = new Map(),
    unfoldTimer = 0,
    isPointerOnIt = false,
    wasNarrow = false,
    drag = null,
    lastHandAt = -1e9,
    cornerTimer = 0;
  const setFixedSpot = (element, left, top) => {
    fixedSpots.set(element, [left, top]);
    moveTo(element, left, top);
  };
  // If a card is waiting for a yes, that comes first: it lies on top (buehne.css), and practice
  // card, line and pill stand next to it for that time. If one finds no space, it is not there
  // meanwhile. After that each stands where it was: wantedSpots says where it belongs, detours
  // where it moved to.
  const wantedSpots = new Map(),
    detours = new Map(),
    CARD_GAP = 10;
  const approvalBox = () => {
    if (!card.classList.contains('da')) return null;
    const placement = placements.get(card);
    return {
      left: placement.targetX - CARD_GAP,
      right: placement.targetX + placement.width + CARD_GAP,
      top: placement.targetY - CARD_GAP,
      bottom: placement.targetY + placement.height + CARD_GAP,
    };
  };
  const overlaps = (left, top, width, height, box) =>
    !!box &&
    left < box.right &&
    left + width > box.left &&
    top < box.bottom &&
    top + height > box.top;
  // Observed anew: otherwise the browser would compare with the size in the last image, and if it
  // had just returned to that, it would say nothing.
  function moveTo(element, left, top) {
    wantedSpots.set(element, [left, top]);
    sizes.set(element, sizeOf(element));
    if (!isMeasuring) {
      resizeObserver.unobserve(element);
      resizeObserver.observe(element);
    }
    avoidCard(element);
  }
  // Its place is computed with its size (sizes), and that changes while it is there: the number
  // grows, the text wraps, the font loads later or is made larger. Then the side that is closer to
  // the edge of the screen stays. If that would put it on the game, it finds a new place.
  const sizes = new Map();
  // If the second part stands below, the pill is only as wide as its text.
  const wrapPill = () => {
    pill.classList.remove('zwei');
    if (
      pill.classList.contains('schmal') &&
      pillStatus.textContent &&
      pillStatus.offsetTop > pillName.offsetTop + 8
    )
      pill.classList.add('zwei');
  };
  // Next to the title the number stands at the right edge, below it at the left one.
  const alignMeasure = () =>
    header.classList.toggle(
      'drunter',
      measure.offsetTop >= titleBox.offsetTop + titleBox.offsetHeight,
    );
  function onResize(element) {
    if (element === pill) wrapPill();
    else alignMeasure();
    const [width, height] = sizeOf(element),
      [oldWidth, oldHeight] = sizes.get(element) || [width, height];
    if (
      (width === oldWidth && height === oldHeight) ||
      element.classList.contains('weg') ||
      (drag && drag.element === element)
    )
      return;
    const [left, top] = wantedSpots.get(element),
      x = clamp(
        left + oldWidth / 2 > innerWidth / 2 ? left + oldWidth - width : left,
        4,
        innerWidth - width - 4,
      ),
      y = clamp(
        top + oldHeight / 2 > innerHeight / 2 ? top + oldHeight - height : top,
        4,
        innerHeight - height - 4,
      );
    if (
      !userSpot &&
      overlaps(x, y, width, height, gameArea) &&
      !overlaps(left, top, oldWidth, oldHeight, gameArea)
    )
      return placeCard();
    if (fixedSpots.has(element)) setFixedSpot(element, x, y);
    else moveTo(element, x, y);
    if (element === pill && isUnfolded) {
      fixedSpots.delete(practiceCard);
      place(practiceCard);
    }
  }
  let isMeasuring = false;
  const resizeObserver = new ResizeObserver(l => {
    isMeasuring = true;
    try {
      l.forEach(q => onResize(q.target));
    } finally {
      isMeasuring = false;
    }
  });
  function avoidCard(element) {
    const [left, top] = wantedSpots.get(element),
      [width, height] = sizeOf(element),
      cardArea = drag && drag.element === element ? null : approvalBox();
    let spot = [left, top]; // while it is being dragged it stays at the mouse, and the card lies above it
    if (!overlaps(left, top, width, height, cardArea)) detours.delete(element);
    else {
      const before = detours.get(element),
        question = [
          cardArea.left,
          cardArea.top,
          cardArea.right,
          cardArea.bottom,
          width,
          height,
          left,
          top,
        ]
          .map(Math.round)
          .join();
      if (!before || before.question !== question)
        detours.set(element, {
          question,
          spot:
            before &&
            before.spot &&
            !overlaps(...before.spot, width, height, cardArea) &&
            before.area === width * height
              ? before.spot
              : findWayOut(element, left, top, width, height, cardArea),
          area: width * height,
        });
      spot = detours.get(element).spot;
    }
    element.classList.toggle('fort', !spot);
    if (spot) {
      const x = Math.round(spot[0]) + 'px',
        y = Math.round(spot[1]) + 'px';
      if (element.style.getPropertyValue('--x') !== x) element.style.setProperty('--x', x);
      if (element.style.getPropertyValue('--y') !== y) element.style.setProperty('--y', y);
    }
  }
  function findWayOut(element, left, top, width, height, cardArea) {
    // As near as possible to its place, next to the card. The practice card does not lie on the
    // game even for that; the pill with "stop" always finds a place.
    const maxLeft = innerWidth - width - 4,
      maxTop = innerHeight - height - 4;
    if (maxLeft < 4 || maxTop < 4) return null;
    const isOnGame = overlaps(left, top, width, height, gameArea),
      blocking = baseObstacles().concat(
        ...[practiceCard, pill]
          .filter(other => other !== element && isShown(other))
          .map(other => other.getBoundingClientRect()),
      );
    if (restMode !== 'weg')
      blocking.push(
        ...Array(3).fill({
          left: figureGoal.x - 52,
          right: figureGoal.x + 52,
          top: figureGoal.y - 48,
          bottom: figureGoal.y + 48,
        }),
      );
    const lefts = [
        left,
        cardArea.left - width,
        cardArea.right,
        MARGIN,
        innerWidth - width - MARGIN,
      ],
      tops = [
        top,
        cardArea.top - height,
        cardArea.bottom,
        MARGIN,
        innerHeight - height - TASKBAR_HEIGHT,
      ];
    for (let i = 0; i <= 12; i++) {
      lefts.push(4 + ((maxLeft - 4) * i) / 12);
      tops.push(4 + ((maxTop - 4) * i) / 12);
    }
    let best = null;
    for (const x of lefts)
      for (const y of tops) {
        if (x < 4 || y < 4 || x > maxLeft || y > maxTop || overlaps(x, y, width, height, cardArea))
          continue;
        const onGame = gameArea ? overlapArea(x, y, width, height, [gameArea]) : 0;
        if (onGame > 0 && !isOnGame && element === practiceCard) continue;
        const cost =
          4 * overlapArea(x, y, width, height, blocking) +
          4 * onGame +
          textBelow(x, y, width, height) +
          60 * Math.hypot(x - left, y - top);
        if (!best || cost < best[0]) best = [cost, x, y];
      }
    return best && [best[1], best[2]];
  }
  const isShown = element =>
    !element.classList.contains('weg') && !element.classList.contains('fort');
  moveReflexAside = () => {
    for (const element of [pill, practiceCard])
      if (!element.classList.contains('weg') && wantedSpots.has(element)) avoidCard(element);
  };
  {
    const base = placeBeside;
    placeBeside = (element, instantly) => {
      base(element, instantly);
      if (element === card) moveReflexAside();
    };
  }
  function findBesideGame(width, height, near, isFigure) {
    // Top left corner for a box next to the game: without drawing and text below, near the figure.
    // null: there is no space.
    const game = {
        left: gameArea.left - GAME_GAP,
        right: gameArea.right + GAME_GAP,
        top: gameArea.top - GAME_GAP,
        bottom: gameArea.bottom + GAME_GAP,
      },
      maxLeft = innerWidth - width - MARGIN,
      maxTop = Math.min(innerHeight - TASKBAR_HEIGHT, floorY() - 4) - height,
      blocking = baseObstacles();
    if (!isFigure && restMode !== 'weg')
      blocking.push(
        ...Array(3).fill({
          left: figureGoal.x - 52,
          right: figureGoal.x + 52,
          top: figureGoal.y - 48,
          bottom: figureGoal.y + 48,
        }),
      );
    if (card.classList.contains('da')) {
      const placement = placements.get(card);
      blocking.push(
        ...Array(3).fill({
          left: placement.targetX - 8,
          right: placement.targetX + placement.width + 8,
          top: placement.targetY - 8,
          bottom: placement.targetY + placement.height + 8,
        }),
      );
    }
    let best = null;
    const lefts = [
        MARGIN,
        game.left - width,
        game.right,
        maxLeft,
        near.x - width / 2,
        near.x - width - 50,
        near.x + 50,
      ],
      tops = [
        MARGIN,
        game.top - height,
        game.bottom,
        maxTop,
        near.y - height / 2,
        near.y - height - 50,
      ];
    for (let i = 1; i < 10; i++) {
      lefts.push(MARGIN + ((maxLeft - MARGIN) * i) / 10);
      tops.push(MARGIN + ((maxTop - MARGIN) * i) / 10);
    }
    for (const x of lefts)
      for (const y of tops) {
        if (
          x < MARGIN - 0.5 ||
          y < MARGIN - 0.5 ||
          x > maxLeft + 0.5 ||
          y > maxTop + 0.5 ||
          (x < game.right - 0.5 &&
            x + width > game.left + 0.5 &&
            y < game.bottom - 0.5 &&
            y + height > game.top + 0.5)
        )
          continue;
        const cost =
          4 * overlapArea(x, y, width, height, blocking) +
          textBelow(x, y, width, height) +
          60 * Math.hypot(x + width / 2 - near.x, y + height / 2 - near.y);
        if (!best || cost < best[0]) best = [cost, x, y];
      }
    return best && [best[1], best[2]];
  }
  function cornerOfGame(width, height) {
    // Of the game, as far as it can be seen.
    const [vertical, horizontal] = [(calmCorner || 'lu')[1], (calmCorner || 'lu')[0]],
      left = Math.max(gameArea.left, 0) + MARGIN,
      right = Math.min(gameArea.right, innerWidth) - MARGIN - width,
      top = Math.max(gameArea.top, 0) + MARGIN,
      bottom = Math.min(gameArea.bottom, innerHeight - 40) - MARGIN - height;
    return [
      clamp(horizontal === 'r' ? right : left, MARGIN, innerWidth - width - MARGIN),
      clamp(vertical === 'o' ? top : bottom, MARGIN, innerHeight - height - MARGIN),
    ];
  }
  const sizeOf = element => [element.offsetWidth, element.offsetHeight],
    atUserSpot = (width, height) => [
      clamp(userSpot.wo[0] * innerWidth - width / 2, 4, innerWidth - width - 4),
      clamp(userSpot.wo[1] * innerHeight - height / 2, 4, innerHeight - height - 4),
    ];
  // The figure itself goes out of the way of the game: next to it, small if need be; if there is no
  // space anywhere, it is not there for that time.
  function moveFigureAway() {
    const fullScale = edgeMargin() / 56; // this large it is when it is not small
    if (!gameArea || isLending || isCardElsewhere) return;
    const isOnGame = scale =>
      figureGoal.x + 50 * scale > gameArea.left &&
      figureGoal.x - 50 * scale < gameArea.right &&
      figureGoal.y + 46 * scale > gameArea.top &&
      figureGoal.y - 46 * scale < gameArea.bottom;
    if (!reflexTakesOver && (restMode === 'weg' || !isOnGame(fullScale))) return;
    // Aurora does not stand next to it: if the game lies on her place, she is not there for that
    // time.
    if (flight) {
      if (reflexTakesOver) return;
      reflexTakesOver = true;
      return updateLending();
    }
    for (const scale of [fullScale, SMALL_SCALE]) {
      const spot = findBesideGame(
        100 * scale,
        92 * scale,
        reflexTakesOver ? { x: innerWidth, y: innerHeight * 0.8 } : figureGoal,
        true,
      );
      if (!spot) continue;
      if (reflexTakesOver) {
        reflexTakesOver = false;
        updateLending();
      }
      isCramped = scale === SMALL_SCALE;
      updateSmall();
      return flyTo(spot[0] + 50 * scale, spot[1] + 46 * scale);
    }
    reflexTakesOver = true;
    updateLending();
  }
  function bringFigureBack() {
    if (reflexTakesOver && !isCardElsewhere) {
      reflexTakesOver = false;
      updateLending();
    }
    if (isCramped) {
      isCramped = false;
      updateSmall();
    }
    if (figureState === 'idle') goHome();
  }
  // What can be seen right now: card or pill, whole or as a line.
  function placeCard() {
    fixedSpots.clear();
    clearTimeout(cornerTimer);
    const element = isRunning ? pill : practiceCard;
    if (isCardElsewhere) {
      hide(practiceCard);
      hide(pill);
      return;
    }
    pill.classList.remove('schmal');
    if (element === practiceCard) hide(pill);
    isNarrow = userSpot
      ? userSpot.schmal
      : !!gameArea && !findBesideGame(...sizeOf(element), figureGoal);
    if (!userSpot && gameArea && isNarrow !== wasNarrow) {
      wasNarrow = isNarrow;
      if (wasNarrow) console.log('REFLEX:' + JSON.stringify({ eng: true }));
    }
    if (!isNarrow) {
      show(element);
      return;
    }
    pill.classList.add('schmal');
    pill.style.minWidth = '';
    if (!isRunning) updateLineText();
    wrapPill();
    if (!isUnfolded) hide(practiceCard);
    // The main program will say in a moment which corner is calm: otherwise it would jump right
    // away.
    if (userSpot || calmCorner || findBesideGame(...sizeOf(pill), figureGoal)) show(pill);
    else {
      hide(pill);
      cornerTimer = setTimeout(() => {
        calmCorner = calmCorner || 'lu';
        show(pill);
      }, 1400);
    }
  }
  function updateLineText() {
    // Round, value, best so far, what it aims for.
    if (!currentReflex || isRunning || !attempts.length) return;
    const last = attempts.at(-1),
      best = bestOf(attempts.slice(0, -1)),
      words = currentReflex.worte,
      describe = attempt =>
        attempt.verloren
          ? words.verloren
          : isStepForm()
            ? formatNumber(+attempt.sekunden || 0) + ' s'
            : formatNumber(countsActions() ? perSecond(attempt) : attempt.punkte || 0);
    pillName.textContent = `${fillIn(words.versuch, { nr: currentReflex.nr })}: ${describe(last)}`;
    pillStatus.textContent = [
      best && words.bisher ? fillIn(words.bisher, { wert: describe(best) }) : '',
      currentReflex.ziel_zeile || '',
    ]
      .filter(Boolean)
      .join(', ');
    if (words.stopp) stopButton.textContent = words.stopp;
    pill.classList.toggle('nur', !words.stopp);
  }
  function unfold(isOn) {
    clearTimeout(unfoldTimer);
    if (isUnfolded === isOn || (isOn && (isRunning || !current))) return;
    isUnfolded = isOn;
    if (isOn) show(practiceCard);
    else if (isNarrow && !isCardElsewhere) {
      hide(practiceCard);
      fixedSpots.delete(practiceCard);
    }
  }
  // At the mouse: on the line the card unfolds, and both can be dragged. If the reflex itself moves
  // the mouse past there, that does not count.
  const isPointerOn = (element, margin = 0) => {
    const box = element.getBoundingClientRect();
    return (
      isShown(element) &&
      pointer.x > box.left - margin &&
      pointer.x < box.right + margin &&
      pointer.y > box.top - margin &&
      pointer.y < box.bottom + margin
    );
  };
  onReflexPointer = () => {
    if (drag) {
      const dx = pointer.x - drag.pointerX,
        dy = pointer.y - drag.pointerY;
      if (drag.hasMoved || Math.hypot(dx, dy) > 5) {
        drag.hasMoved = true;
        const [width, height] = sizeOf(drag.element);
        setFixedSpot(
          drag.element,
          clamp(drag.x + dx, 4, innerWidth - width - 4),
          clamp(drag.y + dy, 4, innerHeight - height - 4),
        );
      }
      return;
    }
    if (!isNarrow || isRunning || pill.classList.contains('weg')) return;
    const isOwnMove =
        handSpot &&
        performance.now() - lastHandAt < 1200 &&
        Math.hypot(pointer.x - handSpot[0], pointer.y - handSpot[1]) < 90,
      isThere =
        !isOwnMove &&
        (isPointerOn(pill) ||
          (isUnfolded && (isPointerOn(practiceCard, 14) || isPointerOn(pill, 14))));
    if (isThere === isPointerOnIt) return;
    isPointerOnIt = isThere;
    clearTimeout(unfoldTimer);
    unfoldTimer = setTimeout(() => unfold(isThere), isThere ? 220 : 420);
  };
  reflexGrip = () => {
    // Only a piece around the mouse, as with the board.
    if (drag)
      return {
        tue: { was: 'reflexzug' },
        k: [pointer.x - 110, pointer.y - 42, pointer.x + 110, pointer.y + 42],
        in: 0,
      };
    const element = [pill, practiceCard].find(element => isPointerOn(element));
    if (!element || (!isRunning && !current)) return null;
    const box = element.getBoundingClientRect();
    return {
      tue: { was: 'reflexzug' },
      k: [
        Math.max(pointer.x - 110, box.left),
        Math.max(pointer.y - 42, box.top),
        Math.min(pointer.x + 110, box.right),
        Math.min(pointer.y + 42, box.bottom),
      ],
      in: 160,
    };
  };
  onReflexFinger = isDown => {
    if (isDown) {
      const element = [pill, practiceCard].find(element => isPointerOn(element));
      if (element) {
        const box = element.getBoundingClientRect(),
          [x, y] = detours.get(element)?.spot || wantedSpots.get(element) || [box.left, box.top];
        drag = { element, x, y, pointerX: pointer.x, pointerY: pointer.y, hasMoved: false };
      }
      return;
    }
    const released = drag;
    drag = null;
    if (!released || !released.hasMoved) return released ? avoidCard(released.element) : undefined;
    const [width, height] = sizeOf(released.element),
      [x, y] = fixedSpots.get(released.element);
    userSpot = {
      wo: [clamp((x + width / 2) / innerWidth, 0, 1), clamp((y + height / 2) / innerHeight, 0, 1)],
      schmal: released.element === pill && isNarrow,
    };
    avoidCard(released.element);
    console.log('REFLEX:' + JSON.stringify(userSpot));
    if (released.element === practiceCard) {
      isNarrow = false;
      hide(pill);
    } else if (isUnfolded) place(practiceCard);
  };
  handlers.reflexplatz = message => {
    userSpot =
      Array.isArray(message.wo) && message.wo.length === 2 && message.wo.every(Number.isFinite)
        ? { wo: message.wo, schmal: !!message.schmal }
        : null;
  };
  function besideLine(width, height) {
    // The card unfolds next to the line: below it, or above it if the line is at the bottom; flush
    // with the side at which it stands.
    const [lineWidth, lineHeight] = sizeOf(pill),
      [x, y] =
        detours.get(pill)?.spot || fixedSpots.get(pill) || cornerOfGame(lineWidth, lineHeight),
      isUpperHalf = y + lineHeight / 2 < innerHeight / 2;
    return [
      clamp(
        x + lineWidth / 2 > innerWidth / 2 ? x + lineWidth - width : x,
        4,
        innerWidth - width - 4,
      ),
      clamp(isUpperHalf ? y + lineHeight + 8 : y - 8 - height, 4, innerHeight - height - 4),
    ];
  }
  function place(element) {
    if (element.classList.contains('weg') || (drag && drag.element === element)) return;
    const isGameOn = !!gameArea || isRunning || !!current;
    if (userSpot && isGameOn) {
      const [width, height] = sizeOf(element),
        [left, top] = atUserSpot(width, height);
      return setFixedSpot(
        element,
        ...(element === practiceCard && isNarrow ? besideLine(width, height) : [left, top]),
      );
    }
    if (gameArea && isGameOn) {
      // Once placed, it stays for the whole run.
      if (fixedSpots.has(element)) return avoidCard(element);
      const [width, height] = sizeOf(element);
      return setFixedSpot(
        element,
        ...(element === practiceCard && isNarrow
          ? besideLine(width, height)
          : findBesideGame(width, height, figureGoal) || cornerOfGame(width, height)),
      );
    }
    const width = element.offsetWidth,
      height = element.offsetHeight,
      reach = 50 * drawnScale(),
      x = figureGoal.x,
      y = figureGoal.y,
      margin = 12,
      placement = placements.get(card),
      blocking = baseObstacles().concat(
        gameArea ? [gameArea] : [],
        card.classList.contains('da')
          ? [
              {
                left: placement.targetX,
                right: placement.targetX + placement.width,
                top: placement.targetY,
                bottom: placement.targetY + placement.height,
              },
            ]
          : [],
      );
    // Next to Aurora not on the taskbar above which she lives.
    const spots = [
      [x - reach - width, y - height * 0.7],
      [x + reach, y - height * 0.7],
      [x - reach - width, y - height - 10],
      [x + reach, y - height - 10],
      [x - width / 2, y - reach - height - 8],
      [x - width / 2, y + reach + 8],
      [margin, innerHeight - height - 60],
      [innerWidth - width - margin, margin],
      [margin, margin],
    ].map(([left, top]) => [
      clamp(left, margin, innerWidth - width - margin),
      clamp(top, margin, floorY() - height - margin),
    ]);
    let best = null;
    spots.forEach(([left, top], i) => {
      const nearFigure =
          Math.max(0, Math.min(left + width, x + reach - 8) - Math.max(left, x - reach + 8)) *
          Math.max(0, Math.min(top + height, y + reach - 8) - Math.max(top, y - reach + 8)),
        cost = overlapArea(left, top, width, height, blocking) + nearFigure * 3 + i * 40;
      if (!best || cost < best[0]) best = [cost, left, top];
    });
    moveTo(element, best[1], best[2]);
  }
  const baseObstacles = obstacles;
  // Its sentence and its card make room.
  obstacles = () =>
    baseObstacles().concat(
      gameArea && (isRunning || isPractising) ? [gameArea] : [],
      [practiceCard, pill].filter(isShown).map(element => element.getBoundingClientRect()),
    );
  const baseFlyTo = flyTo;
  let pendingFrame = 0;
  flyTo = (x, y, closest) => {
    baseFlyTo(x, y, closest);
    if (!pendingFrame && !gameArea)
      pendingFrame = requestAnimationFrame(() => {
        pendingFrame = 0;
        place(practiceCard);
        place(pill);
      });
  };
  const show = element => {
      element.classList.remove('weg');
      place(element);
      onResize(element);
    },
    hide = element => element.classList.add('weg');

  // The line.
  const smoothPath = points => {
    let path = `M${points[0].map(value => value.toFixed(1))}`;
    for (let i = 0; i < points.length - 1; i++) {
      const [before, start, end, after] = [
        points[Math.max(i - 1, 0)],
        points[i],
        points[i + 1],
        points[Math.min(i + 2, points.length - 1)],
      ];
      path += `C${(start[0] + (end[0] - before[0]) / 6).toFixed(1)} ${(start[1] + (end[1] - before[1]) / 6).toFixed(1)} ${(end[0] - (after[0] - start[0]) / 6).toFixed(1)} ${(end[1] - (after[1] - start[1]) / 6).toFixed(1)} ${end.map(value => value.toFixed(1)).join(' ')}`;
    }
    return path;
  };
  const targetAt = share => [
      8 + share * (CHART_WIDTH - 16),
      CHART_HEIGHT - 14 - share * (CHART_HEIGHT - 30),
    ],
    stepShare = (i, count) => (i + 0.5) / Math.max(count, 1);
  function stepsPath(steps) {
    // Through every step, as far off as it was; in between it swings out.
    const count = steps.length,
      points = [targetAt(0)];
    steps.forEach((offset, i) => {
      const [x, y] = targetAt(stepShare(i, count));
      points.push([x, y + (offset || 0) * 30]);
      if (i < count - 1) {
        const [middleX, middleY] = targetAt((stepShare(i, count) + stepShare(i + 1, count)) / 2);
        points.push([middleX, middleY - ((offset || 0) + (steps[i + 1] || 0)) * 9]);
      }
    });
    points.push(targetAt(1));
    return smoothPath(points);
  }
  // If the program counts no points, what it certainly did counts.
  const countsActions = () =>
      !isStepForm() &&
      !attempts.some(attempt => attempt.punkte !== null && attempt.punkte !== undefined),
    actionsOf = attempt => attempt.treffer ?? attempt.haende ?? 0,
    amountOf = attempt => (countsActions() ? actionsOf(attempt) : attempt.punkte || 0),
    perSecond = attempt => attempt.je_s ?? actionsOf(attempt) / Math.max(attempt.sekunden, 0.5);
  const bestAmount = () => Math.max(...attempts.map(amountOf)),
    topAmount = () =>
      Math.max(bestAmount(), Math.min(currentReflex.ziel || 0, bestAmount() * 1.6 || 1e9), 1),
    chartY = points => 72 - (Math.max(points, 0) / topAmount()) * 58,
    chartX = time => 8 + Math.min(time / currentReflex.hoechstens, 1) * 274;
  function pointsPath(attempt) {
    if (countsActions())
      return (
        'M' +
        (
          attempt.handCurve || [
            [0, 0],
            [attempt.sekunden, actionsOf(attempt)],
          ]
        )
          .map(([time, points]) => `${chartX(time).toFixed(1)} ${chartY(points).toFixed(1)}`)
          .join('L')
      );
    let path = 'M8 72',
      y = 72;
    for (const [time, points] of attempt.kurve || []) {
      const nextX = chartX(time),
        nextY = chartY(points);
      path += `L${nextX.toFixed(1)} ${y.toFixed(1)}L${nextX.toFixed(1)} ${nextY.toFixed(1)}`;
      y = nextY;
    }
    return path;
  }
  const isStepForm = () => currentReflex.form === 'griffe',
    valueOf = attempt =>
      isStepForm() ? attempt.sekunden : countsActions() ? perSecond(attempt) : attempt.punkte || 0;
  const rank = attempt =>
      isStepForm()
        ? [attempt.griffe.filter(step => step === 0).length, -attempt.sekunden]
        : [attempt.punkte || 0, attempt.sekunden],
    compareRanks = (a, b) => a[0] - b[0] || a[1] - b[1];
  const bestOf = list =>
    list
      .filter(attempt => !attempt.verloren)
      .reduce(
        (best, attempt) => (!best || compareRanks(rank(attempt), rank(best)) > 0 ? attempt : best),
        null,
      );
  function paint() {
    if (!currentReflex) return;
    const lastIndex = attempts.length - 1,
      last = attempts[lastIndex],
      best = bestOf(attempts.slice(0, -1));
    chart.replaceChildren();
    if (isStepForm())
      addElement('path', '', chart, 'soll').setAttribute('d', `M${targetAt(0)}L${targetAt(1)}`);
    attempts.forEach((attempt, i) => {
      const isOld = i < lastIndex;
      if (i < lastIndex - OLD_LINES && attempt !== best) return;
      if (isStepForm() && !isOld && !attempt.griffe.some(step => step !== null)) return;
      addElement('path', '', chart, 'v' + (isOld ? ' alt' : '')).setAttribute(
        'd',
        isStepForm() ? stepsPath(attempt.griffe) : pointsPath(attempt),
      );
    });
    // The lines before: only the last ones and the best, otherwise it is a tangle after twenty
    // attempts.
    if (isStepForm())
      last.griffe.forEach((offset, i) => {
        const [x, y] = targetAt(stepShare(i, last.griffe.length)),
          group = addElement('g', '', chart, offset === 0 ? 'ok' : offset === null ? 'offen' : ''),
          line = addElement('line', '', group),
          dot = addElement('circle', '', group);
        for (const [name, value] of [
          ['x1', x],
          ['x2', x],
          ['y1', y],
          ['y2', y + (offset || 0) * 30],
        ])
          line.setAttribute(name, value);
        dot.setAttribute('cx', x);
        dot.setAttribute('cy', y);
        dot.setAttribute('r', 4.2);
      });
    else
      attempts.forEach((attempt, i) => {
        if (i < lastIndex - OLD_LINES && attempt !== best) return;
        const [time, points] = countsActions()
            ? [attempt.sekunden, actionsOf(attempt)]
            : attempt.kurve?.at(-1) || [0, 0],
          group = addElement(
            'g',
            '',
            chart,
            attempt.isFinal && currentReflex.ziel && attempt.punkte >= currentReflex.ziel
              ? 'ok'
              : '',
          ),
          dot = addElement('circle', '', group);
        group.style.opacity = i < lastIndex ? 0.55 : 1;
        dot.setAttribute('cx', chartX(time));
        dot.setAttribute('cy', chartY(points));
        dot.setAttribute('r', 4.2);
      });
    const words = currentReflex.worte,
      hits = last.griffe.filter(attempt => attempt === 0).length,
      stepCount = last.griffe.length;
    const describe = attempt =>
      isStepForm()
        ? formatNumber(+attempt.sekunden || 0) + ' s'
        : countsActions()
          ? `${formatNumber(perSecond(attempt))} ${words.je_sekunde || ''}`.trim()
          : `${formatNumber(attempt.punkte || 0)} ${words.einheit}`.trim();
    const widest = [
        ...new Set(
          attempts.map(attempt =>
            attempt.verloren ? words.verloren : describe(attempt).replace(/\d/g, '0'),
          ),
        ),
      ].join('\n'),
      fittedFor = title.textContent + '\n' + widest;
    measure.textContent = last.verloren ? words.verloren : describe(last);
    if (header.dataset.fuer !== fittedFor) {
      header.dataset.fuer = fittedFor;
      measure.dataset.platz = widest;
      alignMeasure();
    }
    attemptLabel.textContent = fillIn(words.versuch, { nr: currentReflex.nr });
    purpose.textContent = currentReflex.ziel_zeile || '';
    if (isNarrow) updateLineText();
    sentence.textContent = last.verloren
      ? fillIn(words.verloren_nach, {
          s: Math.round(last.sekunden),
          was: isStepForm() ? fillIn(words.sitzen, { n: hits, von: stepCount }) : describe(last),
        })
      : countsActions() && words.haende
        ? fillIn(
            last.treffer !== null && last.treffer !== undefined ? words.treffer : words.haende,
            {
              n: actionsOf(last),
              s: Math.round(last.sekunden),
            },
          )
        : isStepForm()
          ? hits === stepCount
            ? fillIn(words.alle, { n: stepCount })
            : fillIn(words.sitzen, { n: hits, von: stepCount })
          : last.isFinal
            ? currentReflex.ziel && last.punkte >= currentReflex.ziel
              ? words.durch
              : fillIn(words.schluss, { s: Math.round(last.sekunden) })
            : fillIn(words.seit, { s: Math.round(last.sekunden) });
    // Up to 24 attempts each has its own bar. After that one stands for several in a row, the best
    // of them, and the last one always for the current one: so it stays calm with twenty as with
    // two hundred.
    const perBar = Math.ceil((attempts.length - 1) / 23) || 1,
      shownAttempts =
        perBar === 1
          ? attempts
          : [
              ...Array.from({ length: Math.ceil(lastIndex / perBar) }, (_, i) => {
                const group = attempts.slice(i * perBar, Math.min((i + 1) * perBar, lastIndex));
                return bestOf(group) || group.at(-1);
              }),
              last,
            ],
      lastBar = shownAttempts.length - 1;
    const barCount = Math.max(MIN_BARS, shownAttempts.length),
      topValue = Math.max(
        ...attempts.filter(attempt => !attempt.verloren).map(valueOf),
        isStepForm() || countsActions() ? 0.1 : topAmount(),
      ),
      barText = attempt =>
        attempt.verloren
          ? '\u00d7'
          : isStepForm()
            ? (+attempt.sekunden).toFixed(1)
            : formatNumber(countsActions() ? perSecond(attempt) : attempt.punkte || 0),
      barWidth = 290 / barCount,
      textWidth = attempt => 8 * barText(attempt).length;
    while (bars.children.length < barCount) {
      const bar = addElement('span', '', bars);
      addElement('i', '', bar);
      bar.append('\u00a0');
    }
    while (bars.children.length > barCount) bars.lastChild.remove();
    const isTight = barCount > 7 || Math.max(...shownAttempts.map(textWidth)) > barWidth;
    // many attempts or long numbers: numbers only on the best and the current one, and on the best
    // only if the two do not touch
    bars.classList.toggle('eng', isTight);
    const numberSpan = i => {
        const width = textWidth(shownAttempts[i]),
          left =
            i < 4
              ? i * barWidth
              : i === barCount - 1
                ? 290 - width
                : (i + 0.5) * barWidth - width / 2;
        return [left, left + width];
      },
      // where the number stands: reflexe.css, .eng
      fitsBeside = i => numberSpan(i)[1] + 8 <= numberSpan(lastBar)[0];
    [...bars.children].forEach((bar, i) => {
      const attempt = shownAttempts[i],
        showsNumber = !isTight || i === lastBar || (attempt === best && fitsBeside(i));
      bar.className =
        (i === lastBar ? 'da' : i < lastBar ? 'war' : '') +
        (attempt && attempt.verloren ? ' aus' : '');
      bar.lastChild.textContent = attempt && showsNumber ? barText(attempt) : '\u00a0';
      bar.firstChild.style.setProperty(
        '--h',
        attempt && !attempt.verloren ? valueOf(attempt) / topValue : 0,
      );
    });
  }

  // The small star: the same as in the glass, two long and two short rays.
  function drawStar(x, y, radius, angle, alpha = 1) {
    if (radius < 1) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    ctx.globalAlpha = alpha;
    const shape = (long, short, waist) => {
      ctx.beginPath();
      ctx.moveTo(0, -long);
      for (const [endX, endY] of [
        [short, 0],
        [0, long],
        [-short, 0],
        [0, -long],
      ]) {
        const angle = Math.atan2(endY, endX) - Math.PI / 4;
        ctx.quadraticCurveTo(Math.cos(angle) * waist, Math.sin(angle) * waist, endX, endY);
      }
      ctx.closePath();
    };
    shape(radius * 1.2, radius * 0.92, radius * 0.25);
    ctx.fillStyle = '#12806f';
    ctx.fill();
    shape(radius, radius * 0.7, radius * 0.15);
    ctx.fillStyle = '#effffb';
    ctx.fill();
    ctx.beginPath();
    ctx.arc(0, 0, radius * 0.15, 0, 7);
    ctx.fill();
    ctx.restore();
  }
  // Every small star starts here: from the highlight on the body, and if it hides in the edge, from
  // there.
  const highlightSpot = () => {
    if (restMode === 'weg') return [fromEdge(-6), hideSpot.y];
    const scale = figure.classList.contains('klein') ? 0.62 : drawnScale();
    return [figureAt.x - 17 * scale, figureAt.y - 13 * scale];
  };
  let dirtyBox = null;
  const clearDirty = () => {
    if (dirtyBox) {
      const [left, top, right, bottom] = dirtyBox;
      ctx.clearRect(left, top, right - left, bottom - top);
      dirtyBox = null;
    }
  };
  // only there is something (schauen.js): otherwise the empty canvas would count as an image across
  // the whole screen
  canvas.paintedBox = () => dirtyBox;
  // Only there it is wiped, not the whole screen.
  const markDirty = (x, y, radius = 34) => {
    dirtyBox = dirtyBox
      ? [
          Math.min(dirtyBox[0], x - radius),
          Math.min(dirtyBox[1], y - radius),
          Math.max(dirtyBox[2], x + radius),
          Math.max(dirtyBox[3], y + radius),
        ]
      : [x - radius, y - radius, x + radius, y + radius];
  };
  function fitCanvas() {
    const ratio = Math.min(devicePixelRatio || 1, 2),
      width = Math.round(innerWidth * ratio),
      height = Math.round(innerHeight * ratio);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
      dirtyBox = null;
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }
  // One canvas, two pictures on it that do not get in each other's way: the flight to where the
  // hand reaches, and the sparkling at the figure. Each is a function (time) -> goes on.
  let flightFrame = null,
    sparkFrame = null,
    pendingPaint = 0;
  const paintFrame = now => {
      pendingPaint = 0;
      fitCanvas();
      clearDirty();
      if (flightFrame && !flightFrame(now)) flightFrame = null;
      if (sparkFrame && !sparkFrame(now)) sparkFrame = null;
      if (flightFrame || sparkFrame) requestPaint();
    },
    requestPaint = () => {
      if (!pendingPaint) pendingPaint = requestAnimationFrame(paintFrame);
    };
  function shine() {
    // It has mastered it: the star rises once and goes back into its highlight.
    const startedAt = performance.now();
    sparkFrame = now => {
      const progress = (now - startedAt) / 900;
      if (progress >= 1) return false;
      const [x, y] =
          restMode === 'weg'
            ? [fromEdge(28), hideSpot.y - (pill.classList.contains('weg') ? 0 : 56)]
            : highlightSpot(),
        scale = reducedMotion ? 1 : Math.sin(Math.PI * Math.min(1, Math.max(progress, 0)) ** 0.7);
      drawStar(
        x,
        y,
        21 * scale,
        0.35 + (reducedMotion ? 0 : progress * 1.4),
        reducedMotion
          ? Math.min(1, progress / 0.2, (1 - progress) / 0.2)
          : Math.min(1, scale * 1.6),
      );
      markDirty(x, y, 34);
      return true;
    };
    requestPaint();
  }
  let handSpot = null,
    starAt = [0, 0],
    starTrail = [],
    homecoming = '',
    seen = { hands: 0, outside: 0, stars: 0 };
  function startStarFlight() {
    // While it runs or practises: the small star leaves the highlight and moves to where the hand
    // reaches. Without animations in Windows it stands there at once.
    starAt = highlightSpot();
    starTrail = [starAt];
    handSpot = null;
    homecoming = '';
    seen = { hands: 0, outside: 0, stars: 0 };
    let angle = 0.3;
    flightFrame = () => {
      if (homecoming) {
        if (reducedMotion) return false;
        handSpot = highlightSpot();
      }
      if (handSpot) {
        const share = reducedMotion ? 1 : 0.34;
        starAt = [
          starAt[0] + (handSpot[0] - starAt[0]) * share,
          starAt[1] + (handSpot[1] - starAt[1]) * share,
        ];
        starTrail.push(starAt);
        if (starTrail.length > (reducedMotion ? 1 : 26)) starTrail.shift();
      }
      for (let i = 1; i < starTrail.length; i++) {
        const [from, to] = [starTrail[i - 1], starTrail[i]],
          alpha = (i / starTrail.length) ** 1.6 * 0.95;
        if (Math.hypot(from[0] - to[0], from[1] - to[1]) < 0.2) continue;
        ctx.lineCap = 'round';
        ctx.globalAlpha = alpha;
        ctx.beginPath();
        ctx.moveTo(...from);
        ctx.lineTo(...to);
        ctx.lineWidth = 5;
        ctx.strokeStyle = 'rgba(10,60,54,.55)';
        ctx.stroke();
        ctx.lineWidth = 2.8;
        ctx.strokeStyle = '#5fd9c6';
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      for (const point of starTrail) markDirty(...point, 8);
      if (!reducedMotion) angle += 0.05;
      if (handSpot) {
        drawStar(...starAt, 23, angle);
        markDirty(...starAt);
        if (
          !homecoming &&
          starAt[0] > 0 &&
          starAt[1] > 0 &&
          starAt[0] < innerWidth &&
          starAt[1] < innerHeight
        )
          seen.stars++;
      }
      if (homecoming && Math.hypot(starAt[0] - handSpot[0], starAt[1] - handSpot[1]) < 5) {
        if (homecoming === 'leuchtet') shine();
        return false;
      }
      return true;
    };
    requestPaint();
  }
  const stopAnimations = () => {
    flightFrame = sparkFrame = null;
    fitCanvas();
    clearDirty();
  };
  // What could not be seen in this run. If star and strokes are missing in video mode, the main
  // program knows already (reflex_signs.py).
  const isFullyVisible = element => {
    const box = element.getBoundingClientRect();
    return (
      isShown(element) &&
      box.width > 0 &&
      box.left >= 0 &&
      box.top >= 0 &&
      box.right <= innerWidth &&
      box.bottom <= innerHeight
    );
  };
  function reportUnseen(action, element, name) {
    const missing = [],
      { hands: handCount, outside, stars: starCount } = seen;
    let reason = '';
    if (element && !isFullyVisible(element)) {
      missing.push(name);
      reason = 'kein Platz';
    }
    if (!starCount && handCount) {
      missing.push('Stern', 'Striche');
      reason = outside === handCount ? 'anderer Bildschirm' : 'nicht gezeichnet';
    }
    if (isAsleep) {
      missing.splice(0, 9, name, 'Stern', 'Striche');
      reason = 'Bühne ausgeblendet';
    }
    if (missing.length)
      console.log('ZEICHEN:' + JSON.stringify({ was: action, fehlt: missing, grund: reason }));
  }
  // A small star jumps out from behind the figure and is gone again after a good half second.
  const outlinePoints = customElements.get('dirigent-blob')?.outlines?.idle || [],
    outlinePath = new Path2D(
      outlinePoints.length
        ? `M${outlinePoints[0] - 64} ${outlinePoints[1] - 64}` +
          Array.from(
            { length: (outlinePoints.length - 2) / 6 },
            (_, i) =>
              'C' +
              outlinePoints
                .slice(2 + i * 6, 8 + i * 6)
                .map(v => (v - 64).toFixed(2))
                .join(' '),
          ).join('')
        : '',
    );
  const easeInOut = t => {
      t = clamp(t, 0, 1);
      return t < 0.5 ? 4 * t * t * t : 1 - (2 - 2 * t) ** 3 / 2;
    },
    springStep = (time, duration, damping) => {
      if (time <= 0) return 0;
      const frequency = (Math.PI * 2) / duration / 1.6,
        damped = frequency * Math.sqrt(1 - damping * damping);
      return (
        1 -
        Math.exp(-damping * frequency * time) *
          (Math.cos(damped * time) + ((damping * frequency) / damped) * Math.sin(damped * time))
      );
    };
  function popStar() {
    // out from behind is not possible: it shines at the edge
    if (restMode === 'weg') return shine();
    const startedAt = performance.now();
    // If she is on her way working, one sees already that something is happening.
    if (flight) {
      if (flight.work.isOn) return;
      sparkFrame = now => {
        const x = figureAt.x,
          y = figureAt.y,
          half = 60 * (figure.classList.contains('klein') ? SMALL_SCALE : drawnScale());
        if (
          !drawAuroraArc(
            ctx,
            Math.max(0, (now - startedAt) / 1000),
            x,
            y,
            half,
            flight.figure.palette,
          )
        )
          return false;
        markDirty(x, y, half);
        return true;
      };
      return requestPaint();
    }
    sparkFrame = now => {
      const time = Math.max(0, (now - startedAt) / 1000),
        duration = reducedMotion ? 1.6 : 0.57;
      if (time >= duration) return false;
      const scale = clamp(
          ((figure.classList.contains('klein') ? 0.62 : drawnScale()) * 60) / 64,
          0.6,
          1.6,
        ),
        x = figureAt.x,
        y = figureAt.y,
        isRightFree = x + 38 * scale + 30 < innerWidth,
        isAboveFree = y - 57 * scale > 0,
        angle = (isAboveFree ? (isRightFree ? -0.27 : -0.73) : isRightFree ? 0.12 : 0.88) * Math.PI,
        rim = (isAboveFree ? 34.26 : 39.07) * scale; // how far its outline reaches in this direction
      const out = reducedMotion
          ? 1
          : (1 - (1 - clamp(time / 0.16, 0, 1)) ** 3) * (1 - easeInOut((time - 0.4) / 0.16)),
        distance = rim + (-7 + (13 * scale + 7) * out),
        starX = x + Math.cos(angle) * distance,
        starY = y + 2 * scale + Math.sin(angle) * distance,
        radius =
          9.5 *
          scale *
          (reducedMotion
            ? 1
            : springStep(time + 0.02, 0.24, 0.5) * (1 - 0.55 * easeInOut((time - 0.4) / 0.16))),
        alpha = reducedMotion ? Math.min(1, time / 0.4, (duration - time) / 0.4) : 1;
      if (!reducedMotion && time < 0.24) {
        ctx.save();
        ctx.globalAlpha = clamp((0.24 - time) / 0.16, 0, 1) * out;
        ctx.lineCap = 'round';
        ctx.lineWidth = 1.8;
        ctx.strokeStyle = '#5fd9c6';
        ctx.beginPath();
        ctx.moveTo(x + Math.cos(angle) * rim, y + 2 * scale + Math.sin(angle) * rim);
        ctx.lineTo(starX, starY);
        ctx.stroke();
        ctx.restore();
      }
      if (radius > 1) {
        const waist = radius * 0.13,
          lineScale = clamp(radius / 11, 0.45, 1.1);
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.translate(starX, starY);
        ctx.rotate(0.35 + (reducedMotion ? 0 : 1.57 * (1 - (1 - clamp(time / 0.34, 0, 1)) ** 3)));
        ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(0, -radius);
        for (const [endX, endY] of [
          [radius * 0.7, 0],
          [0, radius],
          [-radius * 0.7, 0],
          [0, -radius],
        ]) {
          const corner = Math.atan2(endY, endX) - Math.PI / 4;
          ctx.quadraticCurveTo(Math.cos(corner) * waist, Math.sin(corner) * waist, endX, endY);
        }
        ctx.closePath();
        for (const [width, color] of [
          [5, '#12806f'],
          [2.9, '#5fd9c6'],
        ]) {
          ctx.lineWidth = width * lineScale;
          ctx.strokeStyle = color;
          ctx.stroke();
        }
        ctx.fillStyle = '#f2fffc';
        ctx.fill();
        ctx.restore();
      }
      ctx.save();
      ctx.globalCompositeOperation = 'destination-out';
      ctx.translate(x, y);
      ctx.scale(scale, scale);
      ctx.fill(outlinePath);
      ctx.lineWidth = 3;
      ctx.stroke(outlinePath);
      // It comes out from behind the figure, not in front of it.
      ctx.restore();
      markDirty(x + Math.cos(angle) * 50 * scale, y + Math.sin(angle) * 50 * scale, 40 * scale);
      return true;
    };
    requestPaint();
  }

  function reset() {
    clearTimeout(cornerTimer);
    clearTimeout(unfoldTimer);
    isRunning = isPractising = false;
    current = gameArea = drag = null;
    isNarrow = wasNarrow = isUnfolded = isPointerOnIt = false;
    fixedSpots.clear();
    pill.classList.remove('schmal');
    bringFigureBack();
  }
  const toBox = rect => {
    if (!rect) return null;
    const [left, top] = toPage(rect[0], rect[1]),
      [right, bottom] = toPage(rect[2], rect[3]);
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  };
  const later = (ms, action) => {
    clearTimeout(timer);
    timer = setTimeout(action, ms);
  };
  const emptyAttempt = message => ({
    sekunden: 0,
    punkte: message.worte.haende ? null : 0,
    haende: 0,
    griffe: (message.griffe || []).map(() => null),
    kurve: [[0, 0]],
    handCurve: [[0, 0]],
  });
  // If it is tuning a value, every section of the same run counts as an attempt: after "versuch" it
  // goes on without a new "uebt".
  function continueRun() {
    if (isRunning || isPractising || !current || !current.isFinal) return;
    isPractising = true;
    clearTimeout(unfoldTimer);
    if (!isPointerOnIt) unfold(false);
    attempts.push((current = emptyAttempt(currentReflex)));
    currentReflex = { ...currentReflex, nr: currentReflex.nr + 1 };
    if (!currentReflex.ohneFlug) {
      if (flightFrame) homecoming = '';
      else startStarFlight();
    }
    paint();
  }
  const ACTIONS = {
    uebt: message => {
      clearTimeout(timer);
      stopAnimations();
      isRunning = false;
      isPractising = true;
      const before = currentReflex && currentReflex.titel === message.titel ? attempts : [];
      currentReflex = message;
      gameArea = toBox(message.meidet);
      clearTimeout(unfoldTimer);
      isPointerOnIt = isUnfolded = false;
      attempts = [
        ...(message.davor || []).map((attempt, i) => ({
          handCurve: before[i]?.handCurve,
          ...attempt,
          isFinal: true,
        })),
        (current = emptyAttempt(message)),
      ];
      practiceCard.className = 'rx weg rx-' + message.form;
      title.textContent = fillIn(message.worte.uebt, { titel: message.titel });
      moveFigureAway();
      paint();
      placeCard();
      if (!message.ohneFlug) startStarFlight();
    },
    stand: message => {
      continueRun();
      if (isRunning) {
        const hasPoints = message.punkte !== null && message.punkte !== undefined;
        if (hasPoints || message.klicks)
          pillStatus.textContent = fillIn(
            hasPoints ? currentReflex.worte.punkte : currentReflex.worte.zaehlt,
            {
              n: formatNumber(hasPoints ? message.punkte : message.klicks),
            },
          );
        return;
      }
      if (!current || !currentReflex) return;
      current.sekunden = message.sekunden;
      if (message.haende > current.haende) {
        current.haende = message.haende;
        current.handCurve.push([message.sekunden, message.haende]);
        if (current.handCurve.length > 400)
          current.handCurve = current.handCurve.filter((_, i) => i % 2);
      }
      if (message.griffe?.length) current.griffe = message.griffe;
      if (message.punkte !== null && message.punkte !== undefined) {
        current.punkte = message.punkte;
        current.kurve.push([message.sekunden, message.punkte]);
        if (current.kurve.length > 400) current.kurve = current.kurve.filter((_, i) => i % 2);
      }
      paint();
    },
    // if Claude hangs, it does not stay forever
    versuch: message => {
      if (!current) return;
      continueRun();
      if (message.nr > 0) currentReflex = { ...currentReflex, nr: message.nr };
      isPractising = false;
      homecoming = 'still';
      reportUnseen('uebt', isCardElsewhere ? null : isNarrow ? pill : practiceCard, 'Karte');
      if (message.haende > 0) {
        current.haende = message.haende;
        current.treffer = message.treffer;
        current.je_s = message.je_s;
        if (message.treffer > 0)
          current.handCurve = current.handCurve.map(([time, count]) => [
            time,
            (count * message.treffer) / message.haende,
          ]);
        current.handCurve.push([message.sekunden, actionsOf(current)]);
      }
      Object.assign(current, {
        sekunden: message.sekunden,
        punkte: message.punkte,
        griffe: message.griffe?.length ? message.griffe : current.griffe,
        kurve: message.kurve?.length ? message.kurve : current.kurve,
        verloren: !!message.verloren,
        isFinal: true,
      });
      paint();
      if (isNarrow && !isCardElsewhere) {
        clearTimeout(unfoldTimer);
        unfoldTimer = setTimeout(() => {
          unfold(true);
          unfoldTimer = setTimeout(() => {
            if (!isPointerOnIt) unfold(false);
          }, AFTER_ROUND_MS);
        }, PAUSE_MS);
      }
      later(90000, () => {
        hide(practiceCard);
        hide(pill);
        bringFigureBack();
      });
    },
    kann: message => {
      hide(practiceCard);
      reset();
      flightFrame = null;
      pillName.textContent = message.worte.kann;
      pillStatus.textContent = message.worte.kann_s;
      pill.style.minWidth = '';
      pill.classList.add('nur');
      show(pill);
      shine();
      requestAnimationFrame(() => {
        seen.hands = 0;
        reportUnseen('kann', pill, 'Pille');
      });
      later(3600, () => hide(pill));
    },
    // it stays this wide, even if only numbers are in it in a moment
    laeuft: message => {
      clearTimeout(timer);
      currentReflex = message;
      isRunning = true;
      current = null;
      gameArea = toBox(message.meidet);
      isPractising = false;
      if (!(message.spaet > 0)) moveFigureAway();
      if (!message.schon && !message.ohneFlug) startStarFlight();
      if (message.spaet > 0) {
        hide(practiceCard);
        hide(pill);
        popStar();
        return later(message.spaet, () => ACTIONS.laeuft({ ...message, spaet: 0, schon: true }));
      }
      hide(practiceCard);
      pillName.textContent = message.titel;
      pillStatus.textContent = message.worte.laeuft;
      stopButton.textContent = message.worte.stopp;
      pill.classList.remove('nur');
      pill.style.minWidth = '';
      placeCard();
      if (!isNarrow)
        pill.style.minWidth = pill.offsetWidth / parseFloat(getComputedStyle(pill).fontSize) + 'em';
    },
    hand: message => {
      continueRun();
      if (!isRunning && !isPractising) return;
      handSpot = toPage(message.x, message.y);
      lastHandAt = performance.now();
      seen.hands++;
      if (
        handSpot[0] < 0 ||
        handSpot[1] < 0 ||
        handSpot[0] > innerWidth ||
        handSpot[1] > innerHeight
      )
        seen.outside++;
    },
    ende: message => {
      if (!isRunning) return;
      isRunning = false;
      const wasShort = currentReflex.spaet > 0;
      reportUnseen('laeuft', wasShort || isCardElsewhere ? null : pill, 'Pille');
      if (wasShort && ['fertig', 'steht', 'zeit'].includes(message.wie)) {
        homecoming = 'still';
        return clearTimeout(timer);
      }
      const wasStopped = !['fertig', 'steht', 'zeit'].includes(message.wie);
      if (wasStopped) {
        stopAnimations();
        pillName.textContent = message.worte.angehalten;
        pillStatus.textContent = message.worte.angehalten_s;
        pill.style.minWidth = '';
        pill.classList.add('nur');
        if (!isCardElsewhere) show(pill);
      } else homecoming = 'leuchtet';
      later(wasStopped ? 2200 : 1400, () => {
        hide(pill);
        reset();
      });
    },
    weg: () => {
      clearTimeout(timer);
      stopAnimations();
      hide(practiceCard);
      hide(pill);
      reset();
    },
    ecke: message => {
      const next = ['lu', 'ru', 'lo', 'ro'].includes(message.ecke) ? message.ecke : 'lu',
        wasShown = !pill.classList.contains('weg');
      if (next === calmCorner && wasShown) return;
      calmCorner = next;
      if (isNarrow && !isCardElsewhere && !userSpot && (isRunning || current)) {
        clearTimeout(cornerTimer);
        fixedSpots.clear();
        show(pill);
        if (isUnfolded) place(practiceCard);
      }
    },
    drueben: message => {
      // Card, label and figure stand on the other screen now, here are only star and strokes.
      if (isCardElsewhere === !!message.an) return;
      isCardElsewhere = isOnOtherScreen = !!message.an;
      if (isCardElsewhere) {
        clearTimeout(cornerTimer);
        hide(practiceCard);
        hide(pill);
        reflexTakesOver = true;
        if (bubble.classList.contains('da')) handlers.sage({ text: '' });
        return updateLending();
      }
      reflexTakesOver = false;
      updateLending();
      if (isRunning || isPractising) {
        moveFigureAway();
        placeCard();
      }
    },
  };
  handlers.sternchen = popStar;
  handlers.reflex = message => {
    const action = Object.hasOwn(ACTIONS, message.was) && ACTIONS[message.was];
    if (action) action(message);
  };
  // Its sentence stands next to it there.
  {
    const base = handlers.sage;
    handlers.sage = message => {
      if (!isCardElsewhere) base(message);
      else if (!message.text) base(message);
    };
  }
  {
    const base = handlers.karte_weg;
    handlers.karte_weg = message => {
      base(message);
      moveReflexAside();
      if (isUnfolded) {
        fixedSpots.delete(practiceCard);
        place(practiceCard);
      }
    };
  }
  for (const kind of ['umzug', 'schirm']) {
    const base = handlers[kind];
    handlers[kind] = message => {
      base(message);
      if (kind !== 'schirm') return;
      if (gameArea) gameArea = toBox(currentReflex && currentReflex.meidet) || gameArea;
      if (gameArea && (isRunning || current) && [practiceCard, pill].some(isShown)) placeCard();
      else {
        fixedSpots.clear();
        place(practiceCard);
        place(pill);
      }
    };
  }
}
