// Using the figure with the mouse: what appears when, and where a button is right now. How it looks
// is in bedienung.css, the signs in app/symbole.js; what a click does only in dirigent/controls.py.
// Drops: when the mouse goes to the figure, it stays and three drops come loose: settings, typing,
// microphone. While it works, the top one is "stop".
// Mark: a small sign sits on its body only if something is different from usual: microphone off or
// missing (then its light is grey, too), or it listens all the time.
// Away: a small cross appears on it at the same time: one click, and it goes out of the way as with
// "Geh weg" (schirme.geh). That stops nothing, and a card stays.
// Card: "send" and "no" with their shortcuts, for unimportant things the quieter "don't ask again"
// below. Cross: on whatever is below the mouse. Input: the round line next to the figure. Dragging:
// the figure itself and every board.
// The page never takes a click itself. It reports where buttons are (FLAECHEN:) and is told what
// happened to them ("finger"). A button is every element with data-tue='{"was": ...}'. Classes on
// it: drauf (mouse above), unten (pressed).
// This file is the last one in the module and uses what comes before it.
{
  const OPEN_MS = 140,
    CLOSE_MS = 450,
    CROSS_MS = 120,
    NEAR_PX = 260,
    // this long until the drops come and go again; from here on buttons are reported, and how often
    REPORT_MS = 300;
  const SETTLED_MS = { ja: 600, nichtmehr: 600, nein: 250, figur: 120, hervor: 250 },
    // This long a button has to stand still until a click counts: before that it was probably meant
    // for the window below.
    SETTLED_DEFAULT_MS = 180;
  const BODY_RADIUS = 37,
    HOVER_RADIUS = 56,
    DROP_DISTANCE = 94,
    DROP_RADIUS = 23,
    FAN_DEGREES = 35,
    // At size 1: its body; from here on the drops come; how far they fly, how large they are, how
    // far apart; the mark.
    MARK_SCALE = 0.56;
  // the drawing of the necks only reaches this far around the figure: laid across the whole screen
  // it would repaint the figure with every image
  const NECK_REACH = 170;
  const MAX_BODY = 98,
    // What the stage still accepts for one area and for all together (bedienung.HOECHSTENS, SUMME),
    // with some room: if it is too much, no button counts any more.
    MAX_TOTAL_AREA = 58000;
  const { symbol } = globalThis.APP,
    ICONS = { einstellungen: 'regler', halt: 'stopp', tippen: 'tast', mikro: 'mik' };
  const create = (className, parent, action) => {
    const element = document.createElement('div');
    element.className = className;
    if (action) element.dataset.tue = JSON.stringify({ was: action });
    if (parent) parent.append(element);
    return element;
  };
  const box = create('', document.body),
    bodyButton = create('koerper', box, 'figur'),
    neckSvg = addSvg('svg', { id: 'hals', 'aria-hidden': 'true' }, document.body);
  const drops = ['einstellungen', 'tippen', 'mikro'].map((action, index) => {
      const element = create('tropfen', document.body, action);
      element.dataset.rund = '1';
      element.append(symbol(ICONS[action]));
      return {
        element,
        neckPath: addSvg('path', {}, neckSvg),
        index,
        action,
        icon: ICONS[action],
        angle: 0,
        openness: 0,
        speed: 0,
        delayUntil: 0,
      };
    }),
    micDrop = drops[2];
  const caption = create('wort satz', document.body),
    cross = create('kreuz', document.body, 'blase'),
    crossLabel = create('wort', document.body);
  const handles = create('', document.body);
  handles.id = 'griffe';
  for (const className of ['pille', 'ecke nw', 'ecke no', 'ecke sw', 'ecke so'])
    create(className, handles);
  const inputPlate = create('', document.body),
    inputField = create('schreibfeld', inputPlate),
    sendButton = create('knopf tippen_ab', inputPlate, 'tippen_ab');
  sendButton.append(symbol('pfeil'));
  const decisions = create('knoepfe', null),
    shortHint = create('hk', null),
    doneButton = create('knopf fertig', null, 'fertig');
  box.id = 'bedienung';
  inputPlate.id = 'platte';
  cross.id = 'kreuz';
  cross.append(symbol('zu'));
  bodyButton.dataset.rund = cross.dataset.rund = sendButton.dataset.rund = '1';
  for (const element of [
    box,
    caption,
    inputPlate,
    cross,
    crossLabel,
    handles,
    ...drops.map(drop => drop.element),
  ])
    element.setAttribute('aria-hidden', 'true');
  $('kh').before(decisions);
  $('kh').before(shortHint);

  let isOpen = false,
    isNear = false,
    blockedUntil = 0,
    crossAngle = null,
    openTimer = 0,
    closeTimer = 0,
    crossTimer = 0,
    reportTimer = 0,
    pendingMove = null,
    crossTarget = null,
    figureDrag = null,
    listening = { wie: 'name', satz: '' },
    labels = {},
    closedChips = '',
    hasReported = false,
    ownPointer = null;
  const setAction = (element, action) => {
      const text = JSON.stringify(action);
      if (element.dataset.tue !== text) element.dataset.tue = text;
    },
    actionOf = element => JSON.parse(element.dataset.tue).was,
    has = (element, className) => element.classList.contains(className);
  const rectOf = element => {
    const box = element.getBoundingClientRect();
    return { left: box.left, right: box.right, top: box.top, bottom: box.bottom };
  };
  const isInside = (box, margin = 0, point = pointer) =>
    point.x > box.left - margin &&
    point.x < box.right + margin &&
    point.y > box.top - margin &&
    point.y < box.bottom + margin;
  const isBlocked = () =>
    isAsleep ||
    !!movingFrom ||
    has(drawArea, 'an') ||
    has(document.body, 'foto') ||
    has(document.body, 'nur');
  const noteCards = () => [
    ...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)'),
  ];

  // The drops.
  const isDeaf = () => ['aus', 'taub', 'weg'].includes(listening.wie),
    isMarked = () =>
      (isDeaf() || listening.wie === 'immer') &&
      figureState !== 'listening' &&
      !has(figure, 'klein') &&
      restMode !== 'weg' &&
      !isInTransit();
  // Even when it is only waiting for quota something is running that can be stopped: then the line
  // below it says what.
  let isAddonRunning = false; // is an add-on running, such as focus? The stop button stops that, too
  const isWorking = () =>
    ['thinking', 'speaking', 'confirm'].includes(figureState) ||
    has(figure, 'steht') ||
    has($('anlauf'), 'da') ||
    has($('arbeit'), 'an') ||
    isAddonRunning ||
    (typeof isWatching === 'function' && isWatching());
  // The buttons belong to Morph's body. With Aurora they belong to her home: there they open even
  // while she is on her way, and she flies about freely without anything following or holding her.
  const isAtHome = () =>
      !!flight && !(figureDrag && figureDrag.hasMoved) && !isAway() && !restMode && !isInTransit(),
    isTravelling = () => isAtHome() && flight.isOut,
    anchor = () => (isAtHome() ? flight.homeAt : [figureAt.x, figureAt.y]);
  const dropOffset = () => (flight ? 0 : 6 * figureScale),
    center = () => {
      const [x, y] = anchor();
      return [x, y + dropOffset()];
    },
    dropTarget = drop => {
      const [x, y] = center();
      return [
        x + Math.cos(drop.angle) * DROP_DISTANCE * figureScale,
        y + Math.sin(drop.angle) * DROP_DISTANCE * figureScale,
      ];
    };
  // If Aurora points at a spot with her tip, that spot belongs to the window below, even if her
  // buttons are open next to it. Her body takes no mouse on the way.
  const POINTED_PX = 20,
    pointedSpot = () =>
      !figureDrag && !!flight && flight.isOut && flight.manner === 'zeig' ? flight.point : null,
    isOnPointedSpot = (x, y, radius) => {
      const spot = pointedSpot();
      return !!spot && Math.hypot(x - spot[0], y - spot[1]) < radius + POINTED_PX * visibleScale();
    };
  const pointedBox = () => {
    const spot = pointedSpot(),
      radius = POINTED_PX * visibleScale();
    return (
      spot && {
        left: spot[0] - radius,
        right: spot[0] + radius,
        top: spot[1] - radius,
        bottom: spot[1] + radius,
      }
    );
  };
  function updateDrops() {
    // What is on the drops.
    for (const [drop, action, icon] of [
      [drops[0], ...(isWorking() ? ['halt', 'stopp'] : ['einstellungen', 'regler'])],
      [micDrop, 'mikro', isDeaf() ? 'mikaus' : 'mik'],
    ]) {
      if (drop.action !== action) {
        drop.action = action;
        setAction(drop.element, { was: action });
        drop.element.classList.toggle('halt', action === 'halt');
      }
      if (drop.icon !== icon) {
        drop.icon = icon;
        drop.element.replaceChildren(symbol(icon));
      }
    }
    micDrop.element.dataset.wie = listening.wie;
    micDrop.element.classList.toggle('marke', !isOpen && isMarked());
    figure.classList.toggle('taub', isDeaf() && figureState === 'idle');
    placeDrops();
    if (isOpen) showCaption();
  }
  // Where they go when they come loose: towards the middle of the screen. If the card, a sentence
  // or the edge is there, the fan turns on until all three are free.
  const circleHits = (x, y, radius, box) =>
    Math.hypot(Math.max(box.left - x, 0, x - box.right), Math.max(box.top - y, 0, y - box.bottom)) <
    radius;
  // Above the taskbar and with her tip in a corner Aurora has little space around her: at home she
  // opens upwards. If a drop would lie on her sentence, the sentence moves away for that time.
  let hasMovedBubble = false;
  const canMoveBubble = () => !!flight && has(bubble, 'da') && !has(bubble, 'unterschrift');
  function moveBubbleAway() {
    if (
      canMoveBubble() &&
      drops.some(drop =>
        circleHits(...dropTarget(drop), DROP_RADIUS * figureScale + 4, boxAtTarget(bubble, 12)),
      )
    ) {
      hasMovedBubble = true;
      placeBeside(bubble);
    }
  }
  function fanAngles() {
    const [x, y] = center(),
      radius = DROP_RADIUS * figureScale + 4,
      distance = DROP_DISTANCE * figureScale,
      isRight = x > innerWidth / 2,
      downwards = y - dropOffset() < innerHeight / 2 ? 1 : -1,
      isAtHomeNow = has(figure, 'daheim') || isTravelling(),
      forbidden = [cardBox(), has(inputPlate, 'da') && rectOf(inputPlate), pointedBox()].filter(
        Boolean,
      );
    const avoided = [chipsBox, stopwatchBox, $('aufnahme')]
      .filter(element => has(element, 'da'))
      .map(rectOf)
      .concat(
        canMoveBubble() && isAtHomeNow ? [] : bubbleBox() || [],
        noteCards().map(rectOf),
        listBoards().map(board => ({
          left: board.left,
          right: board.right,
          top: board.top,
          bottom: board.bottom,
        })),
      );
    let best = null,
      lowest = 500; // above that there is no place that is not on the card or outside
    for (let degrees = 0; degrees <= 180; degrees += 15)
      for (const direction of degrees ? [1, -1] : [1]) {
        const angles = [-1, 0, 1].map(
          slot =>
            ((isAtHomeNow
              ? -90 + slot * FAN_DEGREES + direction * degrees
              : isRight
                ? 180 - slot * FAN_DEGREES - direction * downwards * degrees
                : slot * FAN_DEGREES + direction * downwards * degrees) *
              Math.PI) /
            180,
        );
        let cost = degrees / 100 + (direction < 0 ? 0.01 : 0);
        for (const angle of angles) {
          const dropX = x + Math.cos(angle) * distance,
            dropY = y + Math.sin(angle) * distance;
          if (
            dropX < radius ||
            dropY < radius ||
            dropX > innerWidth - radius ||
            dropY > floorY() - radius ||
            forbidden.some(box => circleHits(dropX, dropY, radius, box))
          )
            cost += 500;
          cost += 5 * avoided.filter(box => circleHits(dropX, dropY, radius, box)).length;
        }
        if (cost < lowest) {
          lowest = cost;
          best = angles;
        }
      }
    return best;
  }
  function placeDrops() {
    const isMark = isMarked(),
      scale = figureScale,
      [centerX, centerY] = center(),
      round = value => value.toFixed(1);
    let anyNeck = false;
    for (const drop of drops) {
      const isMicMark = drop === micDrop && isMark,
        isShown =
          !isAsleep &&
          (isMicMark || drop.openness > 0.03 || (isOpen && reducedMotion) || isWarmingUp),
        restScale = isMicMark ? MARK_SCALE : 0.5,
        size = clamp(restScale + (1 - restScale) * drop.openness, 0, 1.15) * scale,
        angle = drop.angle,
        distance = 8 + (DROP_DISTANCE * scale - 8) * drop.openness;
      let x = centerX + Math.cos(angle) * distance,
        y = centerY + Math.sin(angle) * distance;
      if (isMicMark) {
        const share = clamp(drop.openness, 0, 1.2),
          markX = centerX - 30 * scale,
          markY = centerY - dropOffset() + 28 * scale;
        x = markX + (x - markX) * share;
        y = markY + (y - markY) * share;
      }
      if (drop.isShown !== isShown) {
        drop.isShown = isShown;
        drop.element.style.visibility = isShown ? 'visible' : 'hidden';
      }
      if (isShown) {
        drop.element.style.transform = `translate(${round(x)}px,${round(y)}px) scale(${size.toFixed(3)})`;
        const layer = isMicMark || drop.openness > 0.7 ? 4 : 2;
        if (drop.layer !== layer) drop.element.style.zIndex = drop.layer = layer;
      }
      const neckShare =
        isShown && (drop.openness > 0.05 || isWarmingUp) && drop.openness < 0.8
          ? 1 - drop.openness / 0.8
          : 0;
      if (neckShare) anyNeck = true;
      if (!neckShare) {
        if (drop.hasNeck) {
          drop.hasNeck = false;
          drop.neckPath.setAttribute('d', '');
        }
        continue;
      }
      drop.hasNeck = true; // the neck gets thinner and tears
      x += NECK_REACH - centerX;
      y += NECK_REACH - centerY;
      const neckX = NECK_REACH + Math.cos(angle) * 14 * scale,
        neckY = NECK_REACH + Math.sin(angle) * 14 * scale,
        normalX = -Math.sin(angle),
        normalY = Math.cos(angle),
        widthAtBody = (14 + 8 * neckShare) * scale,
        widthAtDrop = DROP_RADIUS * size * (0.55 + 0.4 * neckShare),
        waist = Math.max(1, 17 * neckShare) * scale,
        middleX = (neckX + x) / 2 + Math.cos(angle) * 8,
        middleY = (neckY + y) / 2 + Math.sin(angle) * 8;
      drop.neckPath.setAttribute(
        'd',
        `M${round(neckX + normalX * widthAtBody)},${round(neckY + normalY * widthAtBody)}Q${round(middleX + normalX * waist)},${round(middleY + normalY * waist)} ${round(x + normalX * widthAtDrop)},${round(y + normalY * widthAtDrop)}L${round(x - normalX * widthAtDrop)},${round(y - normalY * widthAtDrop)}Q${round(middleX - normalX * waist)},${round(middleY - normalY * waist)} ${round(neckX - normalX * widthAtBody)},${round(neckY - normalY * widthAtBody)}Z`,
      );
    }
    if (anyNeck)
      neckSvg.style.transform = `translate(${round(centerX - NECK_REACH)}px,${round(centerY - NECK_REACH)}px)`;
  }
  // Painted once below its body before they are needed: otherwise the very first painting would
  // hold up the stage in the middle of opening (measured: up to half a second without a graphics
  // card).
  let isWarmingUp = false;
  setTimeout(() => {
    if (isOpen || figureState !== 'idle') return;
    isWarmingUp = true;
    placeDrops();
    setTimeout(() => {
      isWarmingUp = false;
      placeDrops();
    }, 250);
  }, 3000);
  let isSpringing = false,
    springTime = 0;
  function springFrame(now) {
    // Only runs while something moves.
    const dt = Math.min(Math.max(now - springTime, 0) / 1000, 0.032),
      goal = isOpen ? 1 : 0;
    springTime = now;
    let goesOn = false;
    for (const drop of drops) {
      if (drop.delayUntil > now) {
        goesOn = true;
        continue;
      }
      for (let round = 0; round < 2; round++) {
        drop.speed +=
          (((goal - drop.openness) * (goal ? 230 : 320) - drop.speed * (goal ? 20 : 34)) * dt) / 2;
        drop.openness += (drop.speed * dt) / 2;
      }
      if (Math.abs(goal - drop.openness) > 0.002 || Math.abs(drop.speed) > 0.02) goesOn = true;
      else {
        drop.openness = goal;
        drop.speed = 0;
      }
    }
    placeDrops();
    if (goesOn) requestAnimationFrame(springFrame);
    else isSpringing = false;
  }
  function startSpring() {
    if (reducedMotion) {
      for (const drop of drops) {
        drop.openness = isOpen ? 1 : 0;
        drop.speed = 0;
      }
      return placeDrops();
    }
    if (!isSpringing) {
      isSpringing = true;
      springTime = performance.now();
      requestAnimationFrame(springFrame);
    }
  }
  function open() {
    openTimer = 0;
    if (isOpen || isNear || isBlocked() || penGrip || figureDrag) return;
    // it is still flying: again in a moment
    if (
      isAnimating &&
      !isAtHome() &&
      Math.hypot(figureGoal.x - figureAt.x, figureGoal.y - figureAt.y) > 6
    ) {
      openTimer = setTimeout(open, OPEN_MS);
      return;
    }
    const angles = fanAngles();
    isNear = true;
    crossAngle = null;
    if (!angles) {
      findCross();
      updateHover();
      return report();
    }
    isOpen = areButtonsOpen = true; // even where the drops have no space it can be sent away
    const now = performance.now();
    drops.forEach((drop, index) => {
      drop.angle = angles[index];
      drop.delayUntil = reducedMotion ? 0 : now + [70, 35, 0][index];
    });
    figure.classList.add('bedient');
    moveBubbleAway();
    updateDrops();
    startSpring();
    placePlate();
    findCross();
    updateHover();
    report();
  }
  function close() {
    clearTimeout(openTimer);
    clearTimeout(closeTimer);
    openTimer = closeTimer = 0;
    if (!isOpen && !isNear) return;
    isOpen = isNear = areButtonsOpen = false;
    findCross();
    for (const drop of drops) drop.delayUntil = 0;
    figure.classList.remove('bedient');
    caption.classList.remove('da');
    if (hasMovedBubble && canMoveBubble() && !isInside(rectOf(bubble), 14)) placeBeside(bubble);
    hasMovedBubble = false;
    updateDrops();
    startSpring();
    catchUp();
    updateRest();
    findBoard();
    findCross();
    report(); // if there is a board below, it is meant again now
  }
  let beingPlaced = null;
  const basePlaceBeside = placeBeside;
  placeBeside = (element, instantly) => {
    beingPlaced = element;
    basePlaceBeside(element, instantly);
    beingPlaced = null;
    if (isOpen) {
      showCaption();
      placePlate();
    }
  };
  function catchUp() {
    // Without a spot it meant: to its place. If it was fetched in the meantime, that is no longer
    // the one at the edge.
    if (isOpen || isNear || has(inputPlate, 'da') || figureDrag) return;
    const spot = pendingMove;
    pendingMove = null;
    if (spot && spot.length) flyTo(...spot);
    else if (spot && (restMode || isAway())) flyTo();
    else if (flight) flight.goHome();
    else if (spot) goHome(true);
  }
  function showCaption() {
    // What the button below the mouse does. The word stands next to its drop, where it meets no
    // other one and not the card.
    const drop = isOpen && drops.find(drop => has(drop.element, 'drauf')),
      text = drop
        ? drop === micDrop
          ? [listening.satz, labels.klick].filter(Boolean).join('. ')
          : labels[drop.action] || ''
        : '';
    caption.classList.toggle('da', !!text);
    if (!text) return;
    if (caption.textContent !== text) caption.textContent = text;
    const width = caption.offsetWidth,
      height = caption.offsetHeight,
      [x, y] = dropTarget(drop),
      distance = DROP_RADIUS * figureScale + 10,
      cardArea = cardBox(),
      bubbleArea = bubbleBox(),
      isLeft = Math.cos(drop.angle) < 0,
      isSideways = Math.abs(Math.cos(drop.angle)) > 0.5,
      left = [x - distance - width, y - height / 2],
      right = [x + distance, y - height / 2],
      above = [x - width / 2, y - distance - height],
      below = [x - width / 2, y + distance];
    const vertical = Math.sin(drop.angle) < 0 ? [above, below] : [below, above],
      sides = isLeft ? [left, right] : [right, left],
      blocking = [
        ...drops.map(other => {
          const [dropX, dropY] = dropTarget(other),
            radius = DROP_RADIUS * figureScale;
          return {
            left: dropX - radius,
            right: dropX + radius,
            top: dropY - radius,
            bottom: dropY + radius,
          };
        }),
        {
          left: anchor()[0] - 44 * figureScale,
          right: anchor()[0] + 44 * figureScale,
          top: anchor()[1] - 36 * figureScale,
          bottom: anchor()[1] + 40 * figureScale,
        },
        ...ownCrossBox(),
        ...(cardArea ? [cardArea, cardArea, cardArea] : []),
        ...(bubbleArea ? [bubbleArea] : []),
        ...(pointedBox() ? [pointedBox()] : []),
      ];
    let best = null,
      lowest = Infinity;
    for (const [spotX, spotY] of isSideways ? [...sides, ...vertical] : [...vertical, ...sides]) {
      const spot = [
          clamp(spotX, 8, innerWidth - width - 8),
          clamp(spotY, 8, innerHeight - height - 8),
        ],
        cost = overlapArea(spot[0], spot[1], width, height, blocking);
      if (cost < lowest - 1) {
        lowest = cost;
        best = spot;
      }
    }
    // no space left: the sign on the drop says it as well
    if (lowest > 4) return caption.classList.remove('da');
    caption.style.transform = `translate(${Math.round(best[0])}px,${Math.round(best[1])}px)`;
  }

  // At the figure.
  function followFigure() {
    const [x, y] = anchor();
    box.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    if (!isSpringing && (isOpen || isMarked())) placeDrops();
    if (crossTarget && crossTarget.isFigure && has(cross, 'da')) placeCross();
    if (figureDrag && figureDrag.hasMoved && figureDrag.plateOffset)
      movePlateTo(figureAt.x + figureDrag.plateOffset[0], figureAt.y + figureDrag.plateOffset[1]);
  }
  // If a card is waiting, nothing of this lies on its text: that is what the user wants to read or
  // change. placements says where it is still gliding to.
  const boxAtTarget = (element, margin) => {
      if (!has(element, 'da')) return null;
      const placement = placements.get(element);
      return {
        left: placement.targetX - margin,
        right: placement.targetX + placement.width + margin,
        top: placement.targetY - margin,
        bottom: placement.targetY + placement.height + margin,
      };
    },
    cardBox = () => boxAtTarget(card, 8),
    bubbleBox = () => boxAtTarget(bubble, 0);
  // While the mouse is on the figure, holds it, or the input next to it is open, it stays there:
  // otherwise the button would fly away. Where it wanted to go it does afterwards. If it is
  // drawing, that comes first.
  const baseFlyTo = flyTo;
  flyTo = (x, y) => {
    if (
      (isAtHome() ? figureDrag : isOpen || isNear || figureDrag || has(inputPlate, 'da')) &&
      !penGrip
    ) {
      pendingMove = x === undefined ? [] : [x, y];
      return;
    }
    baseFlyTo(x, y);
  };
  const baseApplyPosition = applyPosition;
  applyPosition = () => {
    baseApplyPosition();
    if ((isOpen || isNear) && penGrip && !isAtHome()) close();
    followFigure();
  };
  // If the figure itself moves the mouse past itself, nothing opens (tippe, zug and zeiger say
  // where it put the mouse).
  const isOwnPointer = () =>
    !!ownPointer && Math.hypot(pointer.x - ownPointer[0], pointer.y - ownPointer[1]) <= 6;
  {
    const base = { ...handlers };
    for (const [name, x, y] of [
      ['tippe', 'x', 'y'],
      ['zug', 'x2', 'y2'],
      ['zeiger', 'x', 'y'],
    ])
      if (base[name])
        handlers[name] = message => {
          if (Number.isFinite(message[x]) && Number.isFinite(message[y]))
            ownPointer = toPage(message[x], message[y]);
          base[name](message);
        };
  }

  // The input next to it: the real field lies on the area .schreibfeld (bedienung.baue_eingabe).
  function movePlateTo(x, y) {
    inputPlate.style.left =
      Math.round(clamp(x, 12, innerWidth - inputPlate.offsetWidth - 12)) + 'px';
    inputPlate.style.top =
      Math.round(clamp(y, 12, innerHeight - inputPlate.offsetHeight - 12)) + 'px';
  }
  function placePlate() {
    // Next to the figure towards the middle of the screen, otherwise on the other side, above or
    // below it. Not on the card; if the card needs all the space, never on its buttons.
    if (has(inputPlate, 'da') && !inputPlate.dataset.neu) return;
    delete inputPlate.dataset.neu;
    const [anchorX, anchorY] = anchor(),
      scale = figureScale,
      width = inputPlate.offsetWidth,
      height = inputPlate.offsetHeight,
      cardArea = cardBox(),
      top = anchorY + 6 * scale - height / 2,
      left = [anchorX - 70 * scale - width, top],
      right = [anchorX + 70 * scale, top],
      middle = clamp(anchorX - width / 2, 12, innerWidth - width - 12),
      figureBox = {
        left: anchorX - 46 * scale,
        right: anchorX + 46 * scale,
        top: anchorY - 38 * scale,
        bottom: anchorY + 40 * scale,
      };
    const spots = [
        ...(anchorX > innerWidth / 2 ? [left, right] : [right, left]),
        [middle, anchorY - 62 * scale - height],
        [middle, anchorY + 66 * scale],
        ...(cardArea
          ? [
              [middle, cardArea.bottom],
              [middle, cardArea.top - height],
              [cardArea.right, top],
              [cardArea.left - width, top],
              [middle, 12],
            ]
          : []),
      ],
      placement = placements.get(card),
      buttons = cardArea
        ? [...decisions.children].map(rectOf).map(box => ({
            left: box.left + placement.targetX - placement.x - 8,
            right: box.right + placement.targetX - placement.x + 8,
            top: box.top + placement.targetY - placement.y - 8,
            bottom: box.bottom + placement.targetY - placement.y + 8,
          }))
        : [],
      area = width * height,
      avoided = [chipsBox, stopwatchBox]
        .filter(element => has(element, 'da'))
        .map(rectOf)
        .concat(bubbleBox() || [], noteCards().map(rectOf));
    let best = null,
      lowest = Infinity;
    for (const [spotX, spotY] of spots) {
      const spot = [
          clamp(spotX, 12, innerWidth - width - 12),
          clamp(spotY, 12, innerHeight - height - 12),
        ],
        cost =
          1000 * overlapArea(...spot, width, height, buttons) +
          100 * overlapArea(...spot, width, height, cardArea ? [cardArea] : []) +
          10 * overlapArea(...spot, width, height, [figureBox]) +
          overlapArea(...spot, width, height, avoided);
      if (cost < lowest - area / 50) {
        lowest = cost;
        best = spot;
      }
    }
    movePlateTo(...best);
  }

  // Dragging it away: it is in the way, so it is pushed aside. After that this is its resting
  // place, even after a restart (controls.py remembers it).
  function dragFigure() {
    const dx = pointer.x - figureDrag.pointerX,
      dy = pointer.y - figureDrag.pointerY;
    if (!figureDrag.hasMoved && Math.hypot(dx, dy) < 7) return;
    if (!figureDrag.hasMoved) {
      figureDrag.hasMoved = true;
      close();
      broughtBack();
      if (has(inputPlate, 'da')) {
        const plate = rectOf(inputPlate);
        figureDrag.plateOffset = [plate.left - figureAt.x, plate.top - figureAt.y];
      }
    }
    if (figureDrag.releasedAt) return;
    baseFlyTo(figureDrag.x + dx, figureDrag.y + dy, 0);
    requestScreenChange('figur', EDGE_PX);
  }
  // Across the edge to the neighbour: the stage is a single window and lies on one screen. If the
  // mouse is on the other side, the main program brings the stage there (screens.py, hinueber), and
  // what is held lies below the mouse again at once, gripped at the same spot. If it is released
  // before the stage is there, the stage still comes, and only then it is put down.
  const EDGE_PX = 12,
    // This far the mouse has to be on the other side (real pixels): if it trembles on the edge, the
    // stage does not go back and forth. This long it waits for the stage.
    ARRIVAL_MS = 900;
  let lastRequest = -1e9;
  function isBeyondEdge(margin) {
    if (!rawPointer || !(currentScreen.breite > 0)) return false;
    const [x, y] = rawPointer,
      left = currentScreen.links,
      top = currentScreen.oben;
    return (
      Math.max(
        left - x,
        top - y,
        x - left - currentScreen.breite + 1,
        y - top - currentScreen.hoehe + 1,
      ) > margin
    );
  }
  function requestScreenChange(what, margin) {
    if (!isBeyondEdge(margin)) return false;
    const now = performance.now();
    if (now - lastRequest > ARRIVAL_MS) {
      lastRequest = now;
      console.log('HINUEBER:' + JSON.stringify({ was: what, bei: rawPointer }));
    }
    return true;
  }
  function isStillArriving(drag, what, onTimeout) {
    // Released while the stage is still on its way or about to come.
    if (drag.releasedAt || !(movingFrom || requestScreenChange(what, 0))) return false;
    drag.releasedAt = rawPointer || [0, 0];
    drag.timer = setTimeout(onTimeout, movingFrom ? 3 * ARRIVAL_MS : ARRIVAL_MS);
    return true;
  }
  function onArrived() {
    // The stage is there: what is held lies below the mouse without flying across.
    lastRequest = -1e9;
    if (figureDrag && figureDrag.hasMoved) {
      const drag = figureDrag,
        [x, y] = drag.releasedAt ? toPage(...drag.releasedAt) : [pointer.x, pointer.y];
      drag.x += x - drag.pointerX;
      drag.y += y - drag.pointerY;
      drag.pointerX = x;
      drag.pointerY = y;
      baseFlyTo(drag.x, drag.y, 0);
      figureAt = { x: figureGoal.x, y: figureGoal.y, vx: 0, vy: 0 };
      applyPosition();
      if (flight) flight.stayOnMouse();
      for (const element of placements.keys()) if (has(element, 'da')) placeBeside(element, true);
      if (drag.releasedAt) dropFigure();
    }
    if (isMovingBoard()) {
      // A board: it belongs here now, with everything on it, and stays as large as it was if there
      // is space. The main program is told when it is released.
      const { board, box } = boardDrag,
        width = box.right - box.left,
        height = box.bottom - box.top;
      for (const element of [board, ...elementsOn(board)]) {
        element.dataset.schirm = screenKey();
        element.classList.remove('fremd');
      }
      boardDrag.scale = Math.min(1, (innerWidth - 24) / width, (innerHeight - 24) / height);
      boardDrag.isBeyond = true;
      updateDragTarget();
      boardDrag.current = [...boardDrag.target];
      applyDrag(boardDrag.current);
      layerBoards();
      if (boardDrag.releasedAt) dropBoard();
    }
  }
  // is it moving a board as a whole right now?
  const isMovingBoard = () =>
    !!boardDrag && boardDrag.hasMoved && !boardDrag.corner && !has(boardDrag.board, 'weg');
  // Fetched out of the corner it counts as called back (controls.py _platz).
  function broughtBack() {
    clearTimeout(homeTimer);
    if (isSentAway || restMode) {
      isSentAway = false;
      restMode = '';
      figure.classList.remove('abseits', 'versteckt', 'kuppe');
      updateSmall();
    }
  }
  // Out of the edge: the user holds the dome and pulls. When the figure comes loose, it hangs on
  // the mouse as always when it is dragged. A click without pulling calls it (controls.py _hervor).
  let domeDrag = null;
  function tugDome() {
    if (!domeDrag) return;
    if (Math.hypot(pointer.x - domeDrag.x, pointer.y - domeDrag.y) >= 7) domeDrag.hasMoved = true;
    // It was called in the meantime.
    if (restMode !== 'weg') {
      domeDrag.hasMoved = true;
      return;
    }
    if (hideout) hideout.drag(pointer.x, pointer.y);
    else if (domeDrag.hasMoved) onEdgeFree();
  }
  onEdgeFree = () => {
    if (!domeDrag) return comeOut();
    if (peekAt) [figureAt.x, figureAt.y] = peekAt;
    peekAt = null;
    figureAt.vx = figureAt.vy = 0;
    retractDome();
    broughtBack();
    figureDrag = {
      pointerX: pointer.x,
      pointerY: pointer.y,
      x: figureAt.x,
      y: figureAt.y,
      hasMoved: true,
    };
    const margin = edgeMargin();
    figureGoal = {
      x: clamp(figureAt.x, margin, innerWidth - margin),
      y: clamp(figureAt.y, margin, innerHeight - margin),
    };
    onEdgeChange();
    startAnimation();
    report();
  };
  function dropFigure() {
    const drag = figureDrag;
    if (
      drag.hasMoved &&
      isStillArriving(drag, 'figur', () => {
        if (figureDrag === drag) dropFigure();
      })
    )
      return;
    clearTimeout(drag.timer);
    figureDrag = null;
    if (!drag.hasMoved) return open();
    pendingMove = null;
    // sent away while it was being dragged, or a reflex began: the corner is never its place
    if (isAway()) return flyTo();
    baseFlyTo(figureGoal.x, figureGoal.y);
    onDraggedAway();
    // Aurora flies home (aurora_buehne.js, homeSpot); the main program only learns on which screen
    if (flight) return void console.log('PLATZ:[0.5,1]');
    ownSpot = [figureGoal.x / innerWidth, figureGoal.y / innerHeight];
    ownSpotScreen = [currentScreen.links, currentScreen.oben];
    console.log('PLATZ:' + JSON.stringify(ownSpot));
    if (drag.plateOffset) {
      figureAt.x = figureGoal.x;
      figureAt.y = figureGoal.y;
      figureAt.vx = figureAt.vy = 0;
      inputPlate.dataset.neu = '1';
      applyPosition();
      placePlate();
    }
  }

  // A new bubble does not lie on the open drops and not on the input. The input avoids the card by
  // itself: the card comes first.
  const baseObstacles = obstacles;
  obstacles = () =>
    baseObstacles().concat(
      has(inputPlate, 'da') && beingPlaced !== card ? [inputPlate.getBoundingClientRect()] : [],
      isOpen
        ? drops.map(drop => {
            const [x, y] = dropTarget(drop),
              radius = DROP_RADIUS * figureScale;
            return {
              left: x - radius,
              right: x + radius,
              top: y - radius,
              bottom: y + radius,
              width: 2 * radius,
              height: 2 * radius,
            };
          })
        : [],
      ownCrossBox(),
    );

  // The cross: one, on whatever is below the mouse.
  const numbersOn = board => [
    ...new Set(
      drawnElements()
        .filter(element => element.board === board && element.dataset.nr)
        .map(element => element.dataset.nr),
    ),
  ];
  function closables() {
    // The topmost first; isOutside: the cross sits next to the corner instead of on it.
    const result = [],
      add = (box, action, extra) => {
        if (box.right - box.left > 1 && box.bottom - box.top > 1)
          result.push({ box, tue: action, ...extra });
      };
    if (inputPlate.classList.contains('da'))
      add(rectOf(inputPlate), { was: 'tippen_zu' }, { inside: 'links' });
    if (chipsBox.classList.contains('da')) add(rectOf(chipsBox), { was: 'chips' });
    if (stopwatchBox.classList.contains('da')) add(rectOf(stopwatchBox), { was: 'stoppuhr' });
    // only the pill goes, it goes on watching: the button on the pill ends that
    if (pillBox()) add(pillBox(), { was: 'pille' }, { inside: 'links' });
    if (bubble.classList.contains('da')) add(rectOf(bubble), { was: 'blase' });
    for (const mark of marks.values()) {
      if (mark.isHidden || isElsewhere(mark)) continue;
      const box = boxOf(mark.spec),
        area = {
          left: box.left - 16,
          right: box.right + 16,
          top: box.top - 16,
          bottom: box.bottom + 16,
        };
      add(area, { was: 'marke', id: mark.id }, { isOutside: true });
      if (mark.magnifier) add(mark.magnifier.box, { was: 'marke', id: mark.id });
      if (mark.label && mark.label.classList.contains('da') && isInside(rectOf(mark.label), 4))
        add(rectOf(mark.label), { was: 'marke', id: mark.id });
    }
    for (const noteCard of noteCards())
      add(rectOf(noteCard), { was: 'zettel', name: noteCard.dataset.name }, { inside: true });
    for (const board of listBoards().reverse())
      if (!board.board.isGliding) {
        const numbers = numbersOn(board.board);
        if (numbers.length)
          add(
            { left: board.left, right: board.right, top: board.top, bottom: board.bottom },
            { was: 'tafel', nrn: numbers },
          );
      }
    for (const element of drawnElements())
      if (
        !element.board &&
        element.dataset.nr &&
        !element.classList.contains('fremd') &&
        !element.classList.contains('zeiger')
      )
        add(rectOf(element), { was: 'tafel', nrn: [element.dataset.nr] }, { isOutside: true });
    return result;
  }
  // Its own cross: right next to its body, on the side without drops, where it covers nothing else.
  // Once chosen, it stays there so that it does not jump away from the mouse.
  const CROSS_RADIUS = 16,
    crossSpot = angle => {
      const isSmall = has(figure, 'klein') && !isAtHome(),
        scale = isSmall ? SMALL_SCALE : figureScale,
        distance = (BODY_RADIUS + (flight ? 8 : 0)) * scale + CROSS_RADIUS + 3,
        [x, y] = anchor();
      return [
        x + Math.cos(angle) * distance,
        y + (isSmall ? 2 : 4 * figureScale) + Math.sin(angle) * distance,
      ];
    };
  function crossCost(angle) {
    const [x, y] = crossSpot(angle),
      radius = CROSS_RADIUS + 2;
    let cost =
      x < radius || y < radius || x > innerWidth - radius || y > innerHeight - radius ? 100 : 0;
    if (x > innerWidth - 170 && y < 52) cost += 40; // the X of the window below is there
    if (y > floorY() - radius) cost += 95;
    // with Aurora: the icons in the taskbar and the spot she is pointing at
    if (isOnPointedSpot(x, y, radius)) cost += 90;
    // Not on a drop and not on its neck.
    if (isOpen)
      for (const drop of drops) {
        const [dropX, dropY] = dropTarget(drop);
        if (Math.hypot(dropX - x, dropY - y) < DROP_RADIUS * figureScale + radius + 2) cost += 60;
        if (Math.cos(angle - drop.angle) > 0.72) cost += 30;
      }
    for (const box of [
      cardBox(),
      pointedSpot() ? boxAtTarget(bubble, 12) : bubbleBox(),
      has(inputPlate, 'da') && rectOf(inputPlate),
      !has(figure, 'bedient') && pillBox(),
    ])
      if (box && circleHits(x, y, radius, box)) cost += 80;
    return cost;
  }
  function bestCrossAngle() {
    if (crossAngle === null || crossCost(crossAngle)) {
      const isMirrored = anchor()[0] > innerWidth / 2 ? 0 : 1,
        angles = [
          -45,
          -135,
          45,
          135,
          -90,
          0,
          180,
          90,
          -20,
          -160,
          ...(flight ? [20, 160, 65, 115, -65, -115] : []),
        ].map(degrees => ((isMirrored ? 180 - degrees : degrees) * Math.PI) / 180),
        costs = angles.map(crossCost);
      crossAngle = angles[costs.indexOf(Math.min(...costs))];
    }
    return crossAngle;
  }
  const ownCrossBox = () => {
    if (!isNear) return [];
    const [x, y] = crossSpot(bestCrossAngle()),
      radius = CROSS_RADIUS + 2;
    return [
      {
        left: x - radius,
        right: x + radius,
        top: y - radius,
        bottom: y + radius,
        width: 2 * radius,
        height: 2 * radius,
      },
    ];
  };
  function crossPosition(closable) {
    // At the top right. At the very top right of the screen is the X of the window below: there,
    // and on the notes, the cross sits at the other corner.
    if (closable.isFigure) return crossSpot(bestCrossAngle());
    const box = closable.box,
      offset = closable.isOutside ? 15 : -4,
      y = box.top - offset,
      right = box.right + offset,
      isLeft = closable.inside
        ? closable.inside === 'links' || box.right > innerWidth / 2
        : right > innerWidth - 170 && y < 52;
    return [
      clamp(isLeft ? box.left - offset : right, 20, innerWidth - 20),
      clamp(y, 20, innerHeight - 20),
    ];
  }
  // The board at the mouse: dragging anywhere on it moves it, dragging a corner makes it larger or
  // smaller.
  // Never is the whole board reported, only a piece around the mouse: if the report fails to
  // arrive, every click goes through there again, and the cross closes the board even if the main
  // program does not answer right now.
  const AROUND = [110, 42],
    CORNER_INSIDE = 30,
    CORNER_OUTSIDE = 10,
    STILL_MS = 400,
    HOVER_MS = 140,
    // Piece around the mouse; how far a corner reaches; how long the board has to stand and the
    // mouse to be on it; how much stays on the screen.
    KEEP_VISIBLE = 120;
  let boardDrag = null,
    // what is being dragged; the board below the mouse, and at which corner the mouse is
    hoveredBoard = null;
  const isCovered = () =>
    [card, bubble, inputPlate, chipsBox, stopwatchBox].some(
      element => element.classList.contains('da') && isInside(rectOf(element), 4),
    ) || noteCards().some(element => isInside(rectOf(element)));
  function findBoard() {
    if (boardDrag) return;
    const now = performance.now(),
      before = hoveredBoard,
      board =
        isBlocked() || isOpen || figureDrag || isCovered()
          ? null
          : listBoards().findLast(
              board =>
                !board.board.isGliding &&
                isInside(
                  { left: board.left, right: board.right, top: board.top, bottom: board.bottom },
                  CORNER_OUTSIDE,
                ),
            ),
      cornerSide = (value, start, end) =>
        value < start + CORNER_INSIDE ? -1 : value > end - CORNER_INSIDE ? 1 : 0;
    hoveredBoard = board
      ? {
          ...board,
          corner: [
            cornerSide(pointer.x, board.left, board.right),
            cornerSide(pointer.y, board.top, board.bottom),
          ],
          since: before && before.board === board.board ? before.since : now,
        }
      : null;
    if (hoveredBoard && (!hoveredBoard.corner[0] || !hoveredBoard.corner[1]))
      // next to the edge but at no corner: there is nothing to drag
      hoveredBoard.corner = isInside({
        left: board.left,
        right: board.right,
        top: board.top,
        bottom: board.bottom,
      })
        ? null
        : undefined;
    if (hoveredBoard && hoveredBoard.corner === undefined) hoveredBoard = null;
    handles.classList.toggle('da', !!hoveredBoard);
    if (hoveredBoard) requestLayout(hoveredBoard.board);
    if (hoveredBoard) {
      placeHandles(board);
      const [sideX, sideY] = hoveredBoard.corner || [];
      handles.dataset.an = hoveredBoard.corner
        ? (sideY < 0 ? 'n' : 's') + (sideX < 0 ? 'w' : 'o')
        : '';
    }
  }
  function placeHandles({ left, top, right, bottom }) {
    Object.assign(handles.style, {
      left: left + 'px',
      top: top + 'px',
      width: right - left + 'px',
      height: bottom - top + 'px',
    });
  }
  function gripArea() {
    // At most as large as a button, and always where the mouse is.
    const action = { was: 'zieh' };
    if (boardDrag)
      return {
        tue: action,
        k: [
          pointer.x - AROUND[0],
          pointer.y - AROUND[1],
          pointer.x + AROUND[0],
          pointer.y + AROUND[1],
        ],
        in: 0,
      };
    if (!hoveredBoard) return null;
    const { left, top, right, bottom, corner, board, since } = hoveredBoard,
      waitMs = Math.round(
        Math.max(since + HOVER_MS, (board.restingSince || 0) + STILL_MS) - performance.now(),
      ),
      x = corner && (corner[0] < 0 ? left : right),
      y = corner && (corner[1] < 0 ? top : bottom);
    const area = corner
      ? [
          corner[0] < 0 ? x - CORNER_OUTSIDE : x - CORNER_INSIDE,
          corner[1] < 0 ? y - CORNER_OUTSIDE : y - CORNER_INSIDE,
          corner[0] < 0 ? x + CORNER_INSIDE : x + CORNER_OUTSIDE,
          corner[1] < 0 ? y + CORNER_INSIDE : y + CORNER_OUTSIDE,
        ]
      : [
          Math.max(pointer.x - AROUND[0], left),
          Math.max(pointer.y - AROUND[1], top),
          Math.min(pointer.x + AROUND[0], right),
          Math.min(pointer.y + AROUND[1], bottom),
        ];
    return area[2] > area[0] && area[3] > area[1]
      ? { tue: action, k: area, in: Math.max(0, waitMs) }
      : null;
  }
  function grabBoard() {
    if (!hoveredBoard) return;
    const { board, left, top, right, bottom, corner } = hoveredBoard;
    rushCount++; // what is just being drawn on it is finished at once
    boardDrag = {
      board,
      corner,
      box: { left, top, right, bottom },
      pointerX: pointer.x,
      pointerY: pointer.y,
      startPlacement: new Map(),
      current: [1, left, top],
      target: [1, left, top],
      hasMoved: false,
      lastFrame: 0,
    };
    crossTarget = null;
    cross.classList.remove('da');
    bringToFront(board);
  }
  function updateDragTarget() {
    if (boardDrag.isSettling) return;
    const {
        corner,
        box: { left, top, right, bottom },
        pointerX,
        pointerY,
      } = boardDrag,
      dx = pointer.x - pointerX,
      dy = pointer.y - pointerY,
      width = right - left,
      height = bottom - top;
    if (!boardDrag.hasMoved && Math.hypot(dx, dy) < 5) return;
    if (!boardDrag.hasMoved && corner) boardDrag.isSplit = !!layoutOf(boardDrag.board);
    boardDrag.hasMoved = true;
    if (!corner) {
      const scale = boardDrag.scale || 1,
        [x, y] = boardDrag.releasedAt ? toPage(...boardDrag.releasedAt) : [pointer.x, pointer.y];
      boardDrag.target = [
        scale,
        clamp(
          x - (pointerX - left) * scale,
          KEEP_VISIBLE - width * scale,
          innerWidth - KEEP_VISIBLE,
        ),
        clamp(y - (pointerY - top) * scale, 4, innerHeight - KEEP_VISIBLE / 2),
      ];
      if (!boardDrag.releasedAt) requestScreenChange('tafel', EDGE_PX);
      return keepMoving();
    }
    if (boardDrag.isSplit || layoutOf(boardDrag.board)) {
      // Every side for itself: what is on it is arranged by the space.
      if (boardDrag.target.length < 4) {
        const [scale, x, y] = boardDrag.current;
        boardDrag.isSplit = true;
        boardDrag.current = [x, y, x + width * scale, y + height * scale];
        const layout = boardDrag.board.layout;
        if (layout)
          layout.limit = Math.min(
            1,
            readability(layout, width / layout.mass, height / layout.mass) * 0.98,
          );
      }
      const [cornerX, cornerY] = corner,
        wished = [Math.max(width + cornerX * dx, 200), Math.max(height + cornerY * dy, 110)],
        available = [
          (cornerX < 0 ? right : innerWidth - left) - 4,
          (cornerY < 0 ? bottom : innerHeight - top) - 4,
        ],
        [newWidth, newHeight] = readableSize(
          boardDrag.board.layout,
          Math.min(wished[0], available[0]),
          Math.min(wished[1], available[1]),
          [width, height],
          available,
        );
      boardDrag.target = [
        cornerX < 0 ? right - newWidth : left,
        cornerY < 0 ? bottom - newHeight : top,
        cornerX < 0 ? right : left + newWidth,
        cornerY < 0 ? bottom : top + newHeight,
      ];
      return keepMoving();
    }
    const [cornerX, cornerY] = corner,
      limits = [
        (cornerX < 0 ? right - 4 : innerWidth - 4 - left) / width,
        (cornerY < 0 ? bottom - 4 : innerHeight - 4 - top) / height,
      ]; // the opposite corner stays where it is, and the board keeps its shape
    const scale = clamp(
      1 + (cornerX * dx * width + cornerY * dy * height) / (width * width + height * height),
      Math.max(180 / width, 90 / height),
      Math.max(...[Math.min(...limits), 1]),
    );
    boardDrag.target = [
      scale,
      cornerX < 0 ? right - width * scale : left,
      cornerY < 0 ? bottom - height * scale : top,
    ];
    keepMoving();
  }
  function applyDrag(placement, isFinal) {
    if (boardDrag.corner) requestLayout(boardDrag.board);
    if (placement.length === 4) {
      placeHandles({
        left: placement[0],
        top: placement[1],
        right: placement[2],
        bottom: placement[3],
      });
      const isLively = applyLayout(boardDrag.board, placement, isFinal);
      if (listBoards().length > 1) {
        Object.assign(boardDrag.board.dataset, {
          l: placement[0],
          o: placement[1],
          r: placement[2],
          u: placement[3],
        });
        layerBoards();
      }
      return isLively;
    }
    const [scale, x, y] = placement;
    const {
        board,
        box: { left, top, right, bottom },
        startPlacement,
      } = boardDrag,
      move = [scale, x - scale * left, y - scale * top];
    setBoardBox(board, x, y, x + (right - left) * scale, y + (bottom - top) * scale);
    placeHandles({
      left: x,
      top: y,
      right: x + (right - left) * scale,
      bottom: y + (bottom - top) * scale,
    });
    for (const element of elementsOn(board)) {
      if (!startPlacement.has(element))
        startPlacement.set(element, element.placement || ORIGINAL_PLACEMENT);
      setPlacement(element, compose(move, startPlacement.get(element)));
    }
    // If it is pushed over another one, the writing of that one does not shine through.
    if (listBoards().length > 1) {
      Object.assign(board.dataset, {
        l: x,
        o: y,
        r: x + (right - left) * scale,
        u: y + (bottom - top) * scale,
      });
      layerBoards();
    }
  }
  function keepMoving() {
    if (boardDrag && !boardDrag.isRunning) {
      boardDrag.isRunning = true;
      boardDrag.lastFrame = performance.now();
      requestAnimationFrame(dragFrame);
    }
  }
  function dragFrame(now) {
    // The mouse reports every few hundredths of a second, in between the board glides after it.
    if (!boardDrag) return;
    if (boardDrag.board.classList.contains('weg')) return dropBoard(false);
    const share = reducedMotion ? 1 : 1 - Math.exp(-Math.max(now - boardDrag.lastFrame, 1) / 28);
    boardDrag.lastFrame = now;
    boardDrag.current = boardDrag.current.map(
      (value, index) => value + (boardDrag.target[index] - value) * share,
    );
    const isLively = applyDrag(boardDrag.current),
      remaining = boardDrag.current.map((value, index) =>
        Math.abs(value - boardDrag.target[index]),
      );
    if (
      isLively ||
      (remaining.length === 4
        ? Math.max(...remaining)
        : remaining[1] + remaining[2] + remaining[0] * 1000) > 0.3
    )
      requestAnimationFrame(dragFrame);
    else {
      boardDrag.isRunning = false;
      if (boardDrag.isSettling) dropBoard();
    }
  }
  function dropBoard(doesReport = true, isUrgent = false) {
    if (!boardDrag) return;
    const drag = boardDrag;
    clearTimeout(drag.timer);
    if (doesReport && drag.isBeyond && !drag.isSettling && isMovingBoard()) {
      // On the other side the main program draws it anew: for that it has to lie on the screen
      // completely. If it sticks out, it glides in.
      const [scale, x, y] = drag.target,
        target = [
          scale,
          clamp(x, 8, innerWidth - 8 - (drag.box.right - drag.box.left) * scale),
          clamp(y, 8, innerHeight - 8 - (drag.box.bottom - drag.box.top) * scale),
        ];
      drag.isSettling = true;
      drag.target = target;
      if (Math.hypot(target[1] - x, target[2] - y) > 1 && !reducedMotion && !isUrgent)
        return keepMoving();
    }
    rushCount--;
    if (drag.hasMoved && !drag.board.classList.contains('weg')) {
      applyDrag(drag.target, true);
      const [scale, x, y] = drag.target,
        isFree = drag.target.length === 4,
        box = isFree
          ? { l: drag.target[0], o: drag.target[1], r: drag.target[2], u: drag.target[3] }
          : {
              l: x,
              o: y,
              r: x + (drag.box.right - drag.box.left) * scale,
              u: y + (drag.box.bottom - drag.box.top) * scale,
            };
      ['l', 'o', 'r', 'u'].forEach(side => {
        drag.board.dataset[side] = box[side];
      });
      drag.board.restingSince = performance.now() - STILL_MS;
      const header =
        elementsOn(drag.board).find(
          element => element.dataset.nr && element.classList.contains('kopf'),
        ) || elementsOn(drag.board).find(element => element.dataset.nr);
      if (doesReport && header)
        console.log(
          'TAFEL:' +
            JSON.stringify({
              nr: header.dataset.nr,
              k: [box.l, box.o, box.r, box.u],
              dpr: devicePixelRatio,
              ...(drag.isBeyond ? { drueben: true } : {}),
              ...(isFree && drag.board.layout ? { plan: drag.board.layout.choice } : {}),
            }),
        );
      boardDrag = null;
      enqueue(() =>
        isFree
          ? finishGlide(drag.board).then(() => {
              drag.board.layout = null;
              drag.board.askedAt = 0;
              requestLayout(drag.board);
              return finishBoardMove(drag.board);
            })
          : finishBoardMove(drag.board),
      );
    }
    boardDrag = hoveredBoard = null;
    findBoard();
    report();
  }
  refreshBoardDrag = () => {
    if (boardDrag && boardDrag.hasMoved) updateDragTarget();
  };
  releaseBoard = () => dropBoard(true, true);
  onBoardSettled = () => {
    findBoard();
    findCross();
    report();
  };
  function findCross() {
    const before = crossTarget,
      isFigure = isNear && !figureDrag && !boardDrag && !penGrip && !isBlocked(),
      candidates = isFigure
        ? [{ isFigure: true, tue: { was: 'figur_weg' } }]
        : card.classList.contains('da') && isInside(rectOf(card))
          ? []
          : closables(),
      isShown = cross.classList.contains('da'),
      isAtOldCross = isShown && isInside(rectOf(cross), 14);
    const isSame = other =>
      before &&
      other.tue.was === before.tue.was &&
      other.tue.id === before.tue.id &&
      other.tue.name === before.tue.name &&
      (other.tue.was !== 'tafel' || other.tue.nrn.some(number => before.tue.nrn.includes(number)));
    // if the mouse is on the figure, the figure is meant, whatever lies below: there is only ever
    // one cross
    const closable = isFigure
      ? candidates[0]
      : (isAtOldCross ? candidates.find(isSame) : null) ||
        candidates.find(candidate => isInside(candidate.box, 6));
    if (!closable || (isOpen && !isFigure) || figureDrag || boardDrag) {
      clearTimeout(crossTimer);
      crossTimer = 0;
      crossTarget = null;
      if (isShown) cross.classList.remove('da');
      return;
    }
    const isNew = !isSame(closable);
    crossTarget = closable;
    if (isNew) {
      cross.classList.remove('da');
      clearTimeout(crossTimer);
      crossTimer = setTimeout(() => {
        if (crossTarget) {
          placeCross();
          cross.classList.add('da');
          report();
        }
      }, CROSS_MS);
    } else if (isShown) placeCross();
  }
  function placeCross() {
    const [x, y] = crossPosition(crossTarget);
    cross.style.left = Math.round(x) + 'px';
    cross.style.top = Math.round(y) + 'px';
    setAction(cross, crossTarget.tue);
  }
  function showCrossLabel() {
    // The small label: what will go. Left of the cross, at the left edge right of it.
    const isOn = cross.classList.contains('da') && cross.classList.contains('drauf'),
      action = isOn && actionOf(cross),
      text = isOn ? labels['zu_' + action] || labels.zu_sonst || '' : '';
    crossLabel.classList.toggle('da', !!text);
    if (!text) return;
    if (crossLabel.textContent !== text) crossLabel.textContent = text;
    const x = parseFloat(cross.style.left),
      y = parseFloat(cross.style.top),
      width = crossLabel.offsetWidth,
      height = crossLabel.offsetHeight,
      left = x - 24 - width;
    crossLabel.style.transform = `translate(${Math.round(left < 8 ? x + 24 : left)}px,${Math.round(clamp(y - height / 2, 4, innerHeight - height - 4))}px)`;
  }
  isAtCross = () => cross.classList.contains('da') && isInside(rectOf(cross), 14);

  // Where buttons are right now.
  const restingSince = new WeakMap(),
    isVisible = element =>
      has(element, 'tropfen') ||
      (getComputedStyle(element).visibility === 'visible' && !element.closest('.weg'));
  // A drop counts from the first moment where it is going to be, and only while the drops are open:
  // the mark on the body is no button.
  const buttonBox = element => {
    const drop = drops.find(drop => drop.element === element);
    if (element === dome && domeDrag && domeDrag.hasMoved)
      return { left: -60, right: -40, top: -60, bottom: -40, width: 20, height: 20 };
    if (!drop) return element.getBoundingClientRect();
    const [x, y] = dropTarget(drop),
      radius = DROP_RADIUS * figureScale + 3;
    return {
      left: x - radius,
      right: x + radius,
      top: y - radius,
      bottom: y + radius,
      width: isOpen ? 2 * radius : 0,
      height: 2 * radius,
    };
  };
  // What is seen on top at a spot gets the click there, never something that lies below it: in the
  // order of the layers from the .css files.
  const LAYERS = {
    card: 0,
    cardGround: 1,
    cross: 2,
    reflexButton: 3,
    reflex: 4,
    drops: 5,
    helpers: 6,
    pill: 7,
    figure: 8,
    bubble: 9,
    board: 10,
    edge: 11,
  };
  const layerOf = element =>
    decisions.contains(element)
      ? LAYERS.card
      : element === cross || inputPlate.contains(element) || element === doneButton
        ? LAYERS.cross
        : element.closest('.rx')
          ? LAYERS.reflexButton
          : element.closest('#schau')
            ? LAYERS.pill
            : element === bodyButton
              ? LAYERS.figure
              : element === dome
                ? LAYERS.edge
                : LAYERS.drops;
  // What covers, the topmost first: the card, the result of a collection card (while that asks, the
  // ordinary one of the same size lies below it), the helpers, the sentence.
  const coveringAreas = () =>
    [
      [card, LAYERS.cardGround],
      ...(has(card, 'sammlung')
        ? []
        : [...document.querySelectorAll('.sk-karte.sk-da,.sk-pille.sk-da')].map(element => [
            element,
            LAYERS.cardGround,
          ])),
      [chipsBox, LAYERS.helpers],
      [bubble, LAYERS.bubble],
    ]
      .filter(([element]) => has(element, 'da') || has(element, 'sk-da'))
      .map(([element, layer]) => ({ element, layer, box: rectOf(element) }));
  // Card, sentence and helpers cover what lies below: a click on them triggers nothing there
  // without it being seen. As with the board, only a piece around the mouse belongs to them, and
  // the click does nothing. It only counts once the area has stood for a moment and the mouse is on
  // it: if it only just opened, the window below was still meant.
  // Did the mouse come to the area or the area to the mouse? Sentence and helpers come unasked. If
  // they open where the user is working, the window below still gets the clicks, whatever their
  // rhythm, until the mouse has been taken off them once. Whoever moves onto them after that sees
  // them and means them. The card waits for the user and also counts if it opened below the mouse.
  const shownSince = new Map(),
    cameToPointer = new Set(),
    wasUnderPointer = new Set(),
    LEFT_PX = 24,
    NEVER_MS = 9999;
  let currentCover = null,
    lastPointer = pointer;
  function trackCovers() {
    // With every movement of the mouse, even if there are no buttons right now: otherwise nobody
    // would know where it was when the area opened.
    const now = performance.now(),
      covers = coveringAreas();
    for (const element of shownSince.keys())
      if (!covers.some(cover => cover.element === element))
        for (const memory of [shownSince, cameToPointer, wasUnderPointer]) memory.delete(element);
    for (const { element, layer, box } of covers) {
      if (!shownSince.has(element)) shownSince.set(element, now);
      if (!isInside(box, LEFT_PX)) cameToPointer.delete(element);
      if (!isInside(box)) {
        wasUnderPointer.delete(element);
        continue;
      }
      if (
        !wasUnderPointer.has(element) &&
        layer > LAYERS.cardGround &&
        isInside(box, 0, lastPointer)
      )
        cameToPointer.add(element);
      wasUnderPointer.add(element); // it lies where the mouse already was before
    }
    lastPointer = pointer;
    return covers;
  }
  function coverArea(covers, buttons) {
    const now = performance.now(),
      topCover = covers.find(cover => isInside(cover.box));
    if (!topCover || figureDrag || domeDrag) {
      currentCover = null;
      return null;
    }
    if (!currentCover || currentCover.element !== topCover.element)
      currentCover = { element: topCover.element, since: now };
    const { element, layer, box } = topCover;
    // It only goes through to the window: if something else of the figure lies below, the click
    // would invisibly hit what is behind.
    const isPassedThrough =
      cameToPointer.has(element) &&
      !covers.some(cover => cover !== topCover && isInside(cover.box)) &&
      !listBoards().some(board =>
        isInside({ left: board.left, right: board.right, top: board.top, bottom: board.bottom }),
      ) &&
      !buttons.some(
        area =>
          area.layer > layer &&
          isInside({ left: area.k[0], top: area.k[1], right: area.k[2], bottom: area.k[3] }),
      );
    return {
      tue: { was: 'nichts' },
      layer,
      k: [
        Math.max(pointer.x - AROUND[0], box.left),
        Math.max(pointer.y - AROUND[1], box.top),
        Math.min(pointer.x + AROUND[0], box.right),
        Math.min(pointer.y + AROUND[1], box.bottom),
      ],
      in: isPassedThrough
        ? NEVER_MS
        : Math.max(
            0,
            Math.round(
              Math.max(currentCover.since + HOVER_MS, shownSince.get(element) + STILL_MS) - now,
            ),
          ),
    };
  }
  isUserReading = () => {
    const cover = trackCovers().find(cover => cover.element === bubble);
    return !!cover && isInside(cover.box) && !cameToPointer.has(bubble);
  };
  function clickAreas() {
    const covers = trackCovers();
    if (isBlocked()) return [];
    moveReflexAside();
    if (boardDrag && boardDrag.hasMoved && !card.classList.contains('da')) return [gripArea()];
    if (isOpen) placePlate();
    const now = performance.now(),
      isCardShown = card.classList.contains('da'),
      isBlind = document.body.classList.contains('ohnemaus'),
      // what lies on a collection card comes before everything else
      areas = collectionAreas(isBlind).map(area => ({ ...area, layer: LAYERS.card }));
    for (const element of document.querySelectorAll('[data-tue]')) {
      // It is in the edge, going in or coming out.
      if (element === bodyButton && (restMode === 'weg' || isInTransit())) {
        restingSince.delete(element);
        continue;
      }
      const box = buttonBox(element),
        isOnCard = decisions.contains(element),
        isAlways =
          isOnCard ||
          inputPlate.contains(element) ||
          (!!figureDrag && element === bodyButton) ||
          // while it is being pulled, the dome lies outside: then releasing is no longer a click
          (!!domeDrag && element === dome);
      // Aurora is only just opening into the card: until the buttons are fully seen, no click on
      // them counts.
      if (
        !box.width ||
        (!isVisible(element) && !(domeDrag && element === dome)) ||
        (isOnCard && (!isCardShown || (flight && +getComputedStyle(card).opacity < 0.98)))
      ) {
        restingSince.delete(element);
        continue;
      }
      if (
        !isAlways &&
        Math.hypot(
          Math.max(box.left - pointer.x, 0, pointer.x - box.right),
          Math.max(box.top - pointer.y, 0, pointer.y - box.bottom),
        ) > NEAR_PX
      )
        continue;
      let rest = restingSince.get(element);
      if (
        !rest ||
        Math.hypot(rest.x - box.left, rest.y - box.top) > 2 ||
        rest.tue !== element.dataset.tue
      )
        restingSince.set(
          element,
          (rest = { x: box.left, y: box.top, tue: element.dataset.tue, since: now }),
        );
      const action = JSON.parse(element.dataset.tue);
      if (action.was === 'tippen' || action.was === 'tippen_ab') {
        const field = inputField.getBoundingClientRect();
        action.kasten = [field.left, field.top, field.right, field.bottom];
      }
      areas.push({
        tue: action,
        layer: layerOf(element),
        k: [box.left, box.top, box.right, box.bottom],
        in: isBlind
          ? NEVER_MS
          : Math.max(
              0,
              Math.round((SETTLED_MS[action.was] ?? SETTLED_DEFAULT_MS) - (now - rest.since)),
            ),
        rund: !!element.dataset.rund,
      });
      // reported so that the hook tries it again, but invisible: its time only starts when it is
      // seen again
      if (isBlind) restingSince.delete(element);
    }
    const add = (area, layer) => {
      if (area) areas.push({ ...area, layer });
    };
    add(gripArea(), LAYERS.board);
    add(reflexGrip(), LAYERS.reflex);
    const cover = coverArea(covers, areas);
    if (cover) areas.push(cover);
    areas.sort((first, second) => first.layer - second.layer);
    let total = 0;
    return (
      areas
        .filter(
          area => (total += (area.k[2] - area.k[0]) * (area.k[3] - area.k[1])) <= MAX_TOTAL_AREA,
        )
        // too large together: then the lowest is missing instead of none counting any more
        .map(({ layer, ...area }) => area)
    );
  }
  function report() {
    // With every movement, and again and again as long as something is there: if the report fails
    // to arrive, none of the buttons counts any more.
    clearTimeout(reportTimer);
    const areas = clickAreas(),
      isCardShown = card.classList.contains('da');
    if (areas.length || hasReported)
      console.log(
        'FLAECHEN:' + JSON.stringify({ f: areas, dpr: devicePixelRatio, immer: isCardShown }),
      );
    hasReported = areas.length > 0;
    // a card may be waiting without the mouse ever moving
    if (hasReported || isCardShown || inputPlate.classList.contains('da'))
      reportTimer = setTimeout(report, REPORT_MS);
  }
  // While the card glides, its buttons are no longer where they were reported: report at once,
  // otherwise a yes would still count where "yes" just was.
  {
    const base = placeText;
    let reportedAt = null;
    placeText = (element, placement) => {
      base(element, placement);
      if (
        element !== card ||
        !has(card, 'da') ||
        (reportedAt && Math.hypot(placement.x - reportedAt[0], placement.y - reportedAt[1]) <= 2)
      )
        return;
      reportedAt = [placement.x, placement.y];
      report();
    };
  }
  function updateHover() {
    let hasChanged = false;
    const topCover = coveringAreas().find(cover => isInside(cover.box));
    for (const element of document.querySelectorAll('[data-tue]')) {
      const box = buttonBox(element),
        isNearby =
          box.width &&
          !isBlocked() &&
          isInside(box) &&
          (!topCover || layerOf(element) < topCover.layer),
        isOver =
          !!isNearby &&
          (!element.dataset.rund ||
            Math.hypot(
              pointer.x - (box.left + box.right) / 2,
              pointer.y - (box.top + box.bottom) / 2,
            ) <=
              box.width / 2) &&
          isVisible(element);
      if (isOver !== element.classList.contains('drauf')) {
        element.classList.toggle('drauf', isOver);
        hasChanged = true;
      }
    }
    if (hasChanged) showCaption();
    showCrossLabel();
  }
  function onPointer() {
    if (isBlocked()) {
      if (!(movingFrom && isMovingBoard())) dropBoard(true, true);
      close();
      crossTarget = hoveredBoard = null;
      cross.classList.remove('da');
      crossLabel.classList.remove('da');
      handles.classList.remove('da');
      return report();
    }
    onReflexPointer();
    tugDome();
    if (figureDrag) dragFigure();
    // While it is being dragged, only that counts: looking at every button would cost half of every
    // image.
    if (boardDrag) {
      updateDragTarget();
      if (boardDrag && boardDrag.hasMoved && !card.classList.contains('da')) {
        if (cross.classList.contains('da')) findCross();
        return report();
      }
    }
    const [x, y] = center(),
      distance = Math.hypot(pointer.x - x, pointer.y - y) / figureScale,
      isNearFigure =
        !penGrip &&
        !figureDrag &&
        restMode !== 'weg' &&
        !isInTransit() &&
        performance.now() > blockedUntil &&
        (isOpen || isNear
          ? distance < DROP_DISTANCE + DROP_RADIUS + 22
          : distance < (restMode ? 36 : HOVER_RADIUS) &&
            !isOnPointedSpot(pointer.x, pointer.y, 0) &&
            !((has(figure, 'daheim') || isTravelling()) && pointer.y >= floorY()) &&
            !isOwnPointer()); // whoever wants an icon in the taskbar below her does not mean her
    if (isNearFigure) {
      clearTimeout(closeTimer);
      closeTimer = 0;
      if (!isOpen && !isNear && !openTimer && !inputPlate.classList.contains('da'))
        openTimer = setTimeout(open, OPEN_MS);
    } else {
      clearTimeout(openTimer);
      openTimer = 0;
      if ((isOpen || isNear) && !closeTimer) closeTimer = setTimeout(close, CLOSE_MS);
    }
    findBoard();
    findCross();
    updateHover();
    report();
  }

  // How large the figure is and how large the writing on card, sentence, notes and hints (that on
  // the board belongs to the drawing and stays). While drawing and at the board it is always
  // equally small. It is painted at the size in which it is seen: scaled up it would be blurred.
  function applySize(scaleBefore) {
    // scaleBefore: how large it was to be seen a moment ago; from there it glides to the new size.
    const isSmall = figure.classList.contains('klein'),
      scale = isSmall ? 1 : figureScale;
    figure.style.setProperty('--g', scale);
    bodyButton.style.width = bodyButton.style.height =
      Math.min(2 * BODY_RADIUS * figureScale, MAX_BODY) + 'px';
    bodyButton.style.top = dropOffset() + 'px';
    for (const [element, smallScale] of [
      [blob, 0.6],
      ...(typeof figureBody === 'object' && figureBody.isConnected
        ? [[figureBody, SMALL_SCALE]]
        : []),
    ]) {
      if ((element.drawnScale || 1) !== scale) {
        element.drawnScale = scale;
        element.size = 120 * scale;
        element.style.translate =
          scale === 1 ? '' : `${-60 * (scale - 1)}px ${-60 * (scale - 1)}px`;
        if (element.works) element.draw();
      }
      const goal = isSmall ? smallScale : 1;
      if (!reducedMotion && scaleBefore && Math.abs(scaleBefore / scale - goal) > 0.01)
        element.animate([{ scale: scaleBefore / scale }, { scale: goal }], {
          duration: 320,
          easing: 'cubic-bezier(.2,.8,.2,1)',
        });
    }
    // it is drawing already: its tip depends on its size, so it is set anew
    if (penGrip && (!flight || flight.isPointing)) activeBody.pointTo(...TIP_OFFSET);
  }
  const visibleScale = () => (figure.classList.contains('klein') ? SMALL_SCALE : figureScale);
  const baseUpdateSmall = updateSmall;
  updateSmall = () => {
    const before = visibleScale();
    baseUpdateSmall();
    if (before === visibleScale()) return;
    if (figureScale !== 1) applySize(before);
    updateDrops();
  };
  applySize();

  // Messages.
  const base = { ...handlers },
    after = (name, handler) => {
      const base = handlers[name];
      handlers[name] = message => {
        base(message);
        handler(message);
      };
    };
  after('maus', onPointer);
  for (const name of ['stand', 'persistent', 'arbeit', 'unterricht', 'zuschauen'])
    after(name, updateDrops);
  for (const name of ['schlaf', 'umkreisen', 'foto', 'umzug'])
    after(name, () => {
      placeDrops();
      checkEdgePointer();
      onPointer();
    });
  after('schirm', () => {
    onArrived();
    close();
    inputPlate.dataset.neu = '1';
    placePlate();
    onPointer();
  });
  after('karte_weg', () => {
    updateDrops();
    report();
  });
  // If the user switched the microphone off here, the figure is not asleep: it does not lie flat,
  // only its light is off.
  let lastStateMessage = null;
  const showState = message => {
    lastStateMessage = message;
    base.zustand(
      listening.stumm && message.zustand === 'stopped' ? { ...message, zustand: 'idle' } : message,
    );
    updateDrops();
  };
  handlers.zustand = showState;
  {
    const base = handlers.wo;
    handlers.wo = message => {
      base?.(message);
      isAddonRunning = !!message.an;
      updateDrops();
    };
  }
  // Light means: it is listening.
  if (typeof updateTint === 'function') {
    const base = updateTint;
    updateTint = () => {
      base();
      if (isDeaf() && figureState === 'idle') {
        figureBody.tint = 'grau';
        figureBody.wake();
      }
    };
  }
  handlers.karte = message => {
    const buttonTexts = message.knoepfe || {},
      shortcuts = message.kurz || {};
    close();
    decisions.replaceChildren(
      ...['ja', 'nein', 'nichtmehr']
        .filter(kind => buttonTexts[kind])
        .map(kind => {
          const button = create('knopf ' + kind, null),
            label = document.createElement('span');
          label.textContent = buttonTexts[kind];
          button.append(label);
          if (shortcuts[kind]) {
            const shortcut = document.createElement('small');
            shortcut.textContent = shortcuts[kind];
            button.append(shortcut);
          }
          setAction(button, { was: kind, karte: message.karte });
          return button;
        }),
    );
    emphasize(shortHint, message.hinweis_kurz, message.tasten);
    card.classList.toggle('kurz', !!message.hinweis_kurz);
    base.karte(message);
    updateDrops();
    if (inputPlate.classList.contains('da')) {
      inputPlate.dataset.neu = '1';
      placePlate();
    }
    report();
  };
  handlers.chips = message => {
    // Clicked away, the list stays away until another helper joins or one needs something.
    const list = Array.isArray(message.chips) ? message.chips.filter(Boolean) : [],
      names = list.map(helper => helper.name).join('|');
    if (
      closedChips &&
      (names !== closedChips || list.some(helper => ['wartet', 'fehler'].includes(helper.zustand)))
    )
      closedChips = '';
    base.chips(message);
    chipsBox.dataset.wer = names;
    if (closedChips) chipsBox.classList.remove('da');
  };
  handlers.aufnahme = message => {
    base.aufnahme(message);
    if (message.an) {
      doneButton.textContent = labels.fertig || '';
      $('aufnahme').append(doneButton);
    }
    report();
  };
  handlers.lauscht = message => {
    // Is it listening? And the words on the buttons.
    const wasMuted = !!listening.stumm;
    listening = message;
    labels = message.worte || {};
    doneButton.textContent = labels.fertig || '';
    if (wasMuted !== !!message.stumm && lastStateMessage)
      showState({ zustand: lastStateMessage.zustand });
    if (typeof updateTint === 'function') updateTint();
    updateDrops();
  };
  handlers.bedienung = message => {
    // [buehne] figur and schrift: counts at once, also for what is there already.
    const before = visibleScale();
    if (Number.isFinite(message.figur)) figureScale = clamp(message.figur, 0.8, 1.5);
    if (Number.isFinite(message.schrift)) {
      const fontScale = clamp(message.schrift, 1, 1.3),
        root = document.documentElement;
      root.style.setProperty('--s', fontScale);
      root.classList.toggle('grosseschrift', fontScale !== 1);
    }
    alwaysSmall = !!message.klein;
    const hadHomeSpot = hasHomeSpot;
    hasHomeSpot = !!message.stamm;
    close();
    applySize(before);
    if (typeof remeasure === 'function') remeasure();
    inputPlate.dataset.neu = '1';
    placePlate();
    updateDrops();
    if (!penGrip) {
      if (flight && !isAway()) flight.refit();
      else flyTo(figureGoal.x, figureGoal.y);
    }
    placeAll();
    placeNotes();
    report();
    updateRest();
    if (hasHomeSpot !== hadHomeSpot && figureState === 'idle') goHome(true);
  };
  handlers.platz = message => {
    // Where the user dragged it last time, as a share of the screen: that exists on every one, even
    // if one is missing or smaller.
    const spot =
        Array.isArray(message.wo) &&
        message.wo.length === 2 &&
        message.wo.every(value => Number.isFinite(value) && value >= 0 && value <= 1)
          ? message.wo
          : null,
      isDifferent =
        spot &&
        !(ownSpot && spot.every((value, index) => Math.abs(value - ownSpot[index]) < 0.001));
    const isCleared = !spot && !!ownSpot && hasHomeSpot;
    ownSpot = spot;
    ownSpotScreen = spot && Array.isArray(message.auf) ? message.auf : null;
    // what the user just dragged here stays
    if ((isDifferent || isCleared) && figureState === 'idle' && !figureDrag) goHome(true);
  };
  const toBox = element => {
    const box = element.getBoundingClientRect();
    return [box.left, box.top, box.right, box.bottom];
  };
  handlers.tippen = () => {
    // Said instead of clicked: the field opens where it would open after the click.
    placePlate();
    console.log(
      'EINTIPPEN:' +
        JSON.stringify({
          f: [{ tue: { was: 'tippen', kasten: toBox(inputField) }, k: toBox(sendButton) }],
          dpr: devicePixelRatio,
        }),
    );
  };
  handlers.eingabe = message => {
    inputPlate.classList.toggle('da', !!message.an);
    if (message.an) close();
    catchUp();
    report();
  };
  handlers.finger = message => {
    const action = message.tue && message.tue.was;
    if (message.bei) rawPointer = message.bei;
    // Above a window with higher rights the hook sees nothing: then no buttons.
    document.body.classList.toggle(
      'ohnemaus',
      message.wie === 'blind' ||
        (message.wie !== 'sieht' && document.body.classList.contains('ohnemaus')),
    );
    for (const element of document.querySelectorAll('.unten[data-tue]'))
      element.classList.remove('unten');
    if (message.wie === 'unten') {
      for (const element of document.querySelectorAll('[data-tue]'))
        if (actionOf(element) === action && (element !== cross || cross.classList.contains('da')))
          element.classList.add('unten');
      if (action === 'zieh') grabBoard();
      if (action === 'reflexzug') onReflexFinger(true);
      if (action === 'hervor' && isDomeOut) {
        domeDrag = { x: pointer.x, y: pointer.y, hasMoved: false };
        if (hideout) hideout.grab(pointer.x, pointer.y);
      }
      if (action === 'figur') {
        const [x, y] = anchor();
        figureDrag = { pointerX: pointer.x, pointerY: pointer.y, x, y, hasMoved: false };
      }
      return;
    }
    if (message.wie === 'blind' || message.wie === 'sieht') return report();
    if (domeDrag && (message.wie === 'los' || message.wie === 'klick')) {
      domeDrag = null;
      if (hideout) hideout.release();
      checkEdgePointer();
    }
    if (figureDrag && (message.wie === 'los' || message.wie === 'klick')) dropFigure();
    if (message.wie === 'los' || message.wie === 'klick') onReflexFinger(false);
    if (boardDrag && (message.wie === 'los' || message.wie === 'klick')) {
      const drag = boardDrag;
      if (
        !(
          isMovingBoard() &&
          isStillArriving(drag, 'tafel', () => {
            if (boardDrag === drag) dropBoard();
          })
        )
      )
        dropBoard();
    }
    if (message.wie !== 'klick') return;
    collectionClick(message.tue || {});
    // at once, even if the main program does not answer right now: otherwise board and cross would
    // go on catching clicks
    if (action === 'tafel') removeByNumber(message.tue.nrn || []);
    if (action === 'pille') hidePill();
    // Where to is said by the main program in a moment. Until then nothing opens again below the
    // resting mouse.
    if (action === 'figur_weg') {
      pendingMove = null;
      blockedUntil = performance.now() + 1500;
      close();
    }
    if (action === 'chips') {
      closedChips = chipsBox.dataset.wer || '';
      chipsBox.classList.remove('da');
      placeAll();
    }
    if (!['figur', 'halt', 'mikro', 'zieh', 'reflexzug', 'nichts'].includes(action)) {
      crossTarget = null;
      cross.classList.remove('da');
      showCrossLabel();
    }
    findBoard();
    report();
  };
  isPointerTaken = () =>
    !domeDrag &&
    (isBlocked() ||
      !!figureDrag ||
      isOwnPointer() ||
      isCovered() ||
      listBoards().some(board =>
        isInside({ left: board.left, right: board.right, top: board.top, bottom: board.bottom }),
      ));
  onEdgeChange = () => {
    updateDrops();
    report();
  };
  isDragged = () => !!figureDrag && !!figureDrag.hasMoved;
  refitSize = applySize;
  isInUse = () => !!figureDrag || isNear || has(inputPlate, 'da');
  followFigure();
  updateDrops();
  reportCollectionAreas = report;
}
