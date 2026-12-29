// Watching along (dirigent/watching.py) and "Where is the stage painting right now?"
// (dirigent/underneath.py, video mode without blinking).
// The figure sits down on the upper edge of what it is watching. A little star runs around it once,
// and after that only a light stays on its edge. When the figure discovers what it was waiting for,
// the star outlines that place. The pill says what it is watching and goes away after a few
// seconds; a click on "Beenden" or on the drop "Anhalten" beside the figure ends it.
{
  const box = document.createElement('div'),
    edgeLight = document.createElement('div'),
    pill = document.createElement('div'),
    drawing = document.createElementNS(NS, 'svg');
  box.id = 'schau';
  edgeLight.className = 'kante';
  pill.className = 'pille';
  drawing.id = 'schaurand';
  for (const element of [box, drawing]) element.setAttribute('aria-hidden', 'true');
  const addSvg = (tag, attributes) => {
    const element = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    drawing.append(element);
    return element;
  };
  // data-ring: how far beside the line something else is painted (the star running along it), for
  // "decke"
  const darkLine = addSvg('path', { class: 'dunkel', pathLength: 1, 'data-ring': 28 }),
    lightLine = addSvg('path', { class: 'hell', pathLength: 1, 'data-ring': 28 }),
    star = addSvg('g', { class: 'stern' });
  // The star of the design: two long and two short rays with sharp tips.
  const starPath = (long, short, waist) => {
    let path = `M0,${-long}`;
    for (const [endX, endY] of [
      [short, 0],
      [0, long],
      [-short, 0],
      [0, -long],
    ]) {
      const angle = Math.atan2(endY, endX) - Math.PI / 4;
      path += `Q${(Math.cos(angle) * waist).toFixed(2)},${(Math.sin(angle) * waist).toFixed(2)} ${endX},${endY}`;
    }
    return path + 'Z';
  };
  for (const [path, className] of [
    [starPath(26, 20, 5.5), 'saum'],
    [starPath(22, 15.4, 3.3), 'licht'],
  ]) {
    const ray = document.createElementNS(NS, 'path');
    ray.setAttribute('d', path);
    ray.setAttribute('class', className);
    star.append(ray);
  }
  const line = document.createElement('span'),
    subject = document.createElement('b'),
    purpose = document.createElement('small'),
    button = document.createElement('div');
  line.append(subject, purpose);
  button.className = 'knopf';
  button.dataset.tue = JSON.stringify({ was: 'schau_zu' });
  pill.append(line, button);
  box.append(edgeLight, pill);
  document.body.append(box, drawing);

  const PILL_MS = 7000,
    DISCOVERY_MS = 5200,
    smooth = x => {
      x = clamp(x, 0, 1);
      return x * x * (3 - 2 * x);
    };
  // isSeated: it sits there or is just flying there. wasMovedAway: the user has dragged it away.
  let watching = null,
    seat = null,
    run = 0,
    pillTimer = 0,
    isSeated = false,
    wasMovedAway = false;
  const visibleBox = message => {
    const [left, top] = toPage(message.kasten[0], message.kasten[1]),
      [right, bottom] = toPage(message.kasten[2], message.kasten[3]);
    return {
      left: Math.max(left, 0),
      top: Math.max(top, 0),
      right: Math.min(right, innerWidth),
      bottom: Math.min(bottom, innerHeight),
    };
  };
  // Where it sits. If the window reaches the top, it hangs there small, left of the window's
  // buttons. If the window fills the whole screen (film, game), it moves into the corner.
  function findSeat() {
    // Aurora stays at home: the light is below her then, and the star still runs around the window
    // once
    if (flight) return null;
    const box = visibleBox(watching),
      scale = Math.max(1, figureScale),
      isTight = box.top < 64 * scale || watching.voll;
    if (box.right - box.left < 60 || box.bottom - box.top < 40) return null;
    if (watching.voll) return { x: innerWidth - 40, y: 40, isTight, box };
    // Its base lies exactly on the edge.
    return isTight
      ? { x: Math.max(box.right - 196, box.left + 40), y: box.top + 25, isTight, box }
      : {
          x: Math.max(box.right - 104 * scale, box.left + 44 * scale),
          y: box.top - 27 * scale,
          isTight,
          box,
        };
  }
  function updateSeat(instantly) {
    const hadSeat = !!seat;
    seat = watching && watching.kasten && !wasMovedAway ? findSeat() : null;
    if (!seat) getUp();
    placeEdgeLight();
    // The window is gone or covered: it must not stay hanging in the air.
    if (seat) {
      if (instantly || figureState === 'idle') sitDown();
    } else if (hadSeat && figureState === 'idle') goHome(true);
  }
  // It is small and pale only while it really sits there. When it goes to draw, to the card or to
  // the board it looks as always, and the pill does not stick to it.
  function sitDown() {
    // sent away: only the light on the edge of the window still says that it is watching
    if (isSentAway) return;
    if (!seat || isSeatTaken()) {
      getUp();
      return previousHome();
    }
    clearTimeout(homeTimer);
    isSeated = true;
    updateRest();
    isAtSeat = seat.isTight;
    updateSmall();
    figure.classList.toggle('blass', !!watching.voll);
    flyTo(seat.x, seat.y);
  }
  isSittingOnWindow = () => isSeated;
  function getUp() {
    if (watching) hidePill();
    if (!isSeated && !isAtSeat) return;
    isSeated = isAtSeat = false;
    updateSmall();
    figure.classList.remove('blass');
    updateRest();
  }
  hidePill = () => {
    clearTimeout(pillTimer);
    pill.classList.remove('da');
  };
  // A board stands there right now.
  const isSeatTaken = () => {
    const scale = drawnScale();
    return (
      overlapArea(seat.x - 40 * scale, seat.y - 34 * scale, 80 * scale, 60 * scale, [
        ...listBoards().map(board => ({
          left: board.left,
          right: board.right,
          top: board.top,
          bottom: board.bottom,
        })),
        ...[...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)')].map(element =>
          element.getBoundingClientRect(),
        ),
      ]) > 0
    );
  };
  // It stays where it was put until it watches something new.
  onDraggedAway = () => {
    if (!watching || (seat && Math.hypot(figureGoal.x - seat.x, figureGoal.y - seat.y) < 70))
      return;
    wasMovedAway = true;
    seat = null;
    getUp();
    placeEdgeLight();
  };
  // If the window is covered, minimised or on the other screen, the light shines below the figure,
  // wherever that is.
  function placeEdgeLight() {
    edgeLight.classList.toggle('da', !!watching && !watching.voll);
    if (!watching) return;
    if (!seat) {
      Object.assign(edgeLight.style, {
        left: figureAt.x - 56 + 'px',
        top: figureAt.y + 29 * drawnScale() + 'px',
        width: '112px',
      });
      return edgeLight.style.setProperty('--m', '50%');
    }
    const { left, top, right } = seat.box,
      start = left + 8,
      end = right - 8,
      middle = clamp((seat.x - start) / Math.max(end - start, 1), 0.02, 0.98) * 100;
    Object.assign(edgeLight.style, {
      left: start + 'px',
      top: Math.max(top, 2) + 'px',
      width: Math.max(end - start, 0) + 'px',
    });
    edgeLight.style.setProperty('--m', middle.toFixed(1) + '%');
  }
  function pillBoxAt(center) {
    // Beside the figure if that is at center.
    const width = pill.offsetWidth,
      height = pill.offsetHeight,
      scale = Math.max(drawnScale(), 1),
      leftOfFigure = center.x - 64 * scale - width,
      left = Math.round(leftOfFigure < 8 ? center.x + 64 * scale : leftOfFigure),
      top = Math.round(clamp(center.y - 5 - height / 2, 8, innerHeight - height - 8));
    return { left, top, right: left + width, bottom: top + height, width, height };
  }
  pillBox = () => (pill.classList.contains('da') ? pillBoxAt(figureGoal) : null);
  function placePill() {
    if (!pill.classList.contains('da')) return;
    const box = pillBoxAt(figureAt);
    pill.style.transform = `translate(${box.left}px,${box.top}px)`;
  }
  function showPill(message, duration) {
    subject.textContent = String(message.satz || '');
    purpose.textContent = String(message.was || '');
    purpose.hidden = !message.was;
    button.textContent = String(message.knopf || '');
    button.hidden = !message.knopf;
    pill.classList.toggle('da', !!message.satz && !card.classList.contains('da'));
    placePill();
    clearTimeout(pillTimer);
    if (message.satz) pillTimer = setTimeout(() => pill.classList.remove('da'), duration);
    placeAll(); // its bubble makes room if it is there already
  }
  // Once around. stays: the line remains for a moment (something was discovered), otherwise it goes
  // at once.
  let isDiscovery = false; // is it outlining a discovery right now?
  function circle(box, radius, seconds, stays) {
    const current = ++run;
    isDiscovery = stays;
    const start = clamp(
        stays ? (box.left + box.right) / 2 : seat ? seat.x : (box.left + box.right) / 2,
        box.left + 24,
        box.right - 24,
      ),
      corner = Math.min(radius, (box.right - box.left) / 2, (box.bottom - box.top) / 2);
    const path = `M${start},${box.top}H${box.right - corner}A${corner},${corner} 0 0 1 ${box.right},${box.top + corner}V${box.bottom - corner}A${corner},${corner} 0 0 1 ${box.right - corner},${box.bottom}H${box.left + corner}A${corner},${corner} 0 0 1 ${box.left},${box.bottom - corner}V${box.top + corner}A${corner},${corner} 0 0 1 ${box.left + corner},${box.top}Z`;
    darkLine.setAttribute('d', path);
    lightLine.setAttribute('d', path);
    const length = lightLine.getTotalLength(),
      clear = () => {
        drawing.classList.remove('da');
        darkLine.setAttribute('d', '');
        lightLine.setAttribute('d', '');
      };
    drawing.classList.add('da');
    const setOpacity = opacity => {
        darkLine.style.opacity = opacity;
        lightLine.style.opacity = opacity;
      },
      drawUpTo = share => {
        for (const line of [darkLine, lightLine]) line.style.strokeDashoffset = 1 - share;
      };
    setOpacity(1);
    if (reducedMotion) {
      drawUpTo(1);
      star.style.opacity = 0;
      if (!stays) return clear();
      setTimeout(() => current === run && clear(), DISCOVERY_MS - 1200);
      return;
    }
    const startedAt = performance.now();
    (function onFrame(now) {
      if (current !== run) return;
      const elapsed = Math.max((now - startedAt) / 1000, 0),
        progress = smooth(elapsed / seconds),
        point = lightLine.getPointAtLength(length * progress),
        hold = stays ? 3.2 : 0.12;
      drawUpTo(progress);
      star.style.opacity = elapsed < seconds + 0.16 ? 1 : 0;
      star.setAttribute(
        'transform',
        `translate(${point.x.toFixed(1)},${point.y.toFixed(1)}) rotate(${((0.35 + elapsed * 1.8) * 57.3).toFixed(1)}) scale(${(1 - smooth((elapsed - seconds) / 0.16)).toFixed(3)})`,
      );
      setOpacity(1 - smooth((elapsed - seconds - hold) / 0.55));
      if (elapsed < seconds + hold + 0.6) requestAnimationFrame(onFrame);
      else clear();
    })(startedAt);
  }
  // After every action it returns to its seat, not to the edge of the screen.
  const previousHome = goHome;
  goHome = instantly => {
    previousHome(instantly);
    if (seat && !isSentAway) {
      clearTimeout(homeTimer);
      homeTimer = setTimeout(
        () => {
          if (figureState === 'idle' && !pointedMark && seat) sitDown();
        },
        instantly ? 0 : 1200,
      );
    }
  };
  const previousPlace = applyPosition;
  applyPosition = () => {
    if (penGrip && (isSeated || pill.classList.contains('da'))) getUp();
    previousPlace();
    placePill();
    if (watching && !seat) placeEdgeLight();
  };
  const previousFly = flyTo;
  // Anywhere else: it does not sit any more.
  flyTo = (x, y, edge) => {
    if (seat && isSeated && (x !== seat.x || y !== seat.y)) getUp();
    previousFly(x, y, edge);
  };
  const previousObstacles = obstacles;
  // its bubble lies beside the pill, never below it
  obstacles = () => previousObstacles().concat(pillBox() || []);
  isWatching = () => !!watching;
  // {an, kasten (screen pixels, the window), voll, satz, was, knopf, neu}: neu means that it has
  // just begun or is now watching something else; otherwise it only moves with the window.
  handlers.zuschauen = message => {
    if (!message.an) {
      const before = watching;
      watching = seat = null;
      wasMovedAway = false;
      run++;
      drawing.classList.remove('da');
      lightLine.setAttribute('d', '');
      darkLine.setAttribute('d', '');
      updateSeat();
      if (message.satz) showPill(message, message.was ? 5000 : 2200);
      else pill.classList.remove('da');
      if (before && figureState === 'idle') goHome(true);
      return;
    }
    const isNew = !!message.neu || !watching,
      boxBefore = watching && watching.kasten;
    if (!watching || message.satz) wasMovedAway = false;
    watching = message;
    // The window moves: the star would go on where the window was.
    if (!isNew && !isDiscovery && JSON.stringify(boxBefore) !== JSON.stringify(message.kasten)) {
      run++;
      drawing.classList.remove('da');
    }
    updateSeat(isNew);
    if (!isNew) return;
    if (isSeated || (!seat && !wasMovedAway && !restMode)) showPill(message, PILL_MS);
    if ((seat || (flight && message.kasten)) && !message.voll)
      circle(seat ? seat.box : visibleBox(message), 14, 0.95, false);
  };
  // {kasten or nothing, satz, was}: what it was waiting for is there.
  handlers.entdeckt = message => {
    if (Array.isArray(message.kasten) && message.kasten.length === 4) {
      const box = visibleBox(message);
      if (box.right - box.left > 20 && box.bottom - box.top > 12)
        circle(
          { left: box.left - 9, top: box.top - 9, right: box.right + 9, bottom: box.bottom + 9 },
          11,
          0.5,
          true,
        );
    }
    if (message.satz) showPill(message, DISCOVERY_MS);
    if (handlers.geschafft) handlers.geschafft();
  };
  {
    const previous = handlers.schirm;
    handlers.schirm = message => {
      previous(message);
      if (watching) updateSeat(true);
    };
  }

  // Where is the stage painting right now? For a photo that includes it, the program replaces
  // exactly these places by the window below. That is why this is not a list of names but
  // everything that is there and paints: something new on the stage counts by itself. Better a bit
  // too large than too small. What consists of a border only (the frame while working or listening)
  // counts as four strips.
  // The surface for circling something is 0.8 percent black, which nobody sees, not even Claude.
  const toNumber = value => parseFloat(value) || 0,
    isInvisible = color => {
      const alpha =
        color === 'transparent'
          ? 0
          : (/^rgba\(.*,\s*([\d.e-]+)\)$/.exec(color)?.[1] ??
            /\/\s*([\d.e-]+)\)$/.exec(color)?.[1]);
      return alpha !== undefined && +alpha <= 0.015;
    };
  function shadowReach(shadow) {
    // How far a shadow reaches outwards and inwards.
    const outside = [0, 0, 0, 0];
    let inside = 0;
    if (!shadow || shadow === 'none') return { outside, inside };
    for (const part of shadow.split(/,(?![^(]*\))/)) {
      const [x = 0, y = 0, blur = 0, spread = 0] = (
          part.replace(/[a-z-]+\([^)]*\)/g, '').match(/-?[\d.]+px/g) || []
        ).map(toNumber),
        reach = blur + spread;
      if (/inset/.test(part)) inside = Math.max(inside, reach + Math.max(Math.abs(x), Math.abs(y)));
      else
        [reach - x, reach - y, reach + x, reach + y].forEach((side, index) => {
          outside[index] = Math.max(outside[index], side);
        });
    }
    return { outside, inside };
  }
  function paintedBoxes() {
    const boxes = new Map(),
      dpr = devicePixelRatio,
      add = (name, left, top, right, bottom) => {
        left = Math.max(left, 0);
        top = Math.max(top, 0);
        right = Math.min(right, innerWidth);
        bottom = Math.min(bottom, innerHeight);
        if (!(right - left > 0.2 && bottom - top > 0.2)) return;
        const box = [
            Math.floor(left * dpr),
            Math.floor(top * dpr),
            Math.ceil(right * dpr),
            Math.ceil(bottom * dpr),
          ],
          known = boxes.get(name);
        boxes.set(
          name,
          known
            ? [
                Math.min(known[0], box[0]),
                Math.min(known[1], box[1]),
                Math.max(known[2], box[2]),
                Math.max(known[3], box[3]),
              ]
            : box,
        );
      };
    const addRing = (name, box, thickness, margin) => {
      const [left, top, right, bottom] = [
        box.left - margin,
        box.top - margin,
        box.right + margin,
        box.bottom + margin,
      ];
      add(name + '|o', left, top, right, box.top + thickness);
      add(name + '|u', left, box.bottom - thickness, right, bottom);
      add(name + '|l', left, top, box.left + thickness, bottom);
      add(name + '|r', box.right - thickness, top, right, bottom);
    };
    const isLarge = box => box.width > innerWidth * 0.7 && box.height > innerHeight * 0.7;
    function visit(element, name) {
      if (
        element.nodeType !== 1 ||
        ['SCRIPT', 'STYLE', 'LINK', 'DEFS', 'defs', 'linearGradient', 'title'].includes(
          element.nodeName,
        )
      )
        return;
      const style = getComputedStyle(element);
      if (style.display === 'none' || +style.opacity === 0) return;
      // A surface over everything that knows itself where something is on it.
      if (typeof element.paintedBox === 'function') {
        const box = element.paintedBox();
        if (box) add(name, ...box);
        return;
      }
      const box = element.getBoundingClientRect(),
        isVisible = style.visibility === 'visible',
        blurred = /blur\(([\d.]+)px/.exec(style.filter),
        margin =
          2 +
          (blurred ? 3 * toNumber(blurred[1]) : 0) +
          // what is moving right now will be a bit further in the next image
          (element.getAnimations && element.getAnimations().length ? 14 : 0);
      if (element.namespaceURI === NS && element.nodeName !== 'svg') {
        // A shape: its box does not know the width of the stroke.
        if (element.nodeName === 'g' && !element.querySelector('[data-ring]')) {
          if (box.width || box.height)
            add(name, box.left - 14, box.top - 14, box.right + 14, box.bottom + 14);
          return;
        }
        if (element.nodeName === 'g')
          return [...element.children].forEach((child, index) => visit(child, `${name}.${index}`));
        if (isVisible && (box.width || box.height))
          element.dataset.ring
            ? addRing(name, box, toNumber(element.dataset.ring), toNumber(element.dataset.ring))
            : add(name, box.left - 14, box.top - 14, box.right + 14, box.bottom + 14);
        return;
      }
      const hasArea = box.width > 0 && box.height > 0,
        children = [
          ...element.children,
          ...(element.shadowRoot ? element.shadowRoot.children : []),
        ];
      const hasPseudo = ['::before', '::after'].some(pseudo => {
        const pseudoStyle = getComputedStyle(element, pseudo);
        return (
          pseudoStyle.content !== 'none' &&
          pseudoStyle.content !== 'normal' &&
          pseudoStyle.display !== 'none'
        );
      });
      if (isVisible && !hasArea && hasPseudo)
        // has no area itself and still paints; how far, nobody says
        add(name, box.left - 40, box.top - 40, box.right + 40, box.bottom + 40);
      if (isVisible && hasArea && element.nodeName !== 'svg') {
        const { outside, inside } = shadowReach(style.boxShadow),
          border = Math.max(
            ...['Top', 'Right', 'Bottom', 'Left'].map(side =>
              style[`border${side}Style`] === 'none' || isInvisible(style[`border${side}Color`])
                ? 0
                : toNumber(style[`border${side}Width`]),
            ),
          );
        const hasText = [...element.childNodes].some(
          child => child.nodeType === 3 && child.nodeValue.trim(),
        );
        const isFilled =
          !isInvisible(style.backgroundColor) ||
          style.backgroundImage !== 'none' ||
          hasText ||
          hasPseudo ||
          ['CANVAS', 'IMG', 'VIDEO', 'INPUT'].includes(element.nodeName) ||
          !!element.shadowRoot;
        if (isFilled)
          add(
            name,
            box.left - outside[0] - margin,
            box.top - outside[1] - margin,
            box.right + outside[2] + margin,
            box.bottom + outside[3] + margin,
          );
        else if (border || inside || outside.some(reach => reach > 0))
          addRing(name, box, border + inside + 2, Math.max(...outside) + margin);
      }
      const countsChildren =
        (element.parentNode === document.body && isLarge(box)) ||
        element.id === 'zettel' ||
        // an empty container over everything: its children count one by one, otherwise a thing
        // counts as one
        (!hasArea && element.id !== 'figur');
      // while she works, her body is not where her place is: together it would be half the screen
      children.forEach((child, index) =>
        visit(
          child,
          countsChildren
            ? `${name}/${child.id || (child.dataset && (child.dataset.nr || child.dataset.name)) || index}`
            : child.nodeName === 'DIRIGENT-AURORA'
              ? name + '|leib'
              : name,
        ),
      );
    }
    if (
      getComputedStyle(document.body).display !== 'none' &&
      +getComputedStyle(document.body).opacity !== 0
    )
      [...document.body.children].forEach((element, index) =>
        visit(element, element.id || `k${index}`),
      );
    return [...boxes].map(([name, box]) => [name, ...box]);
  }
  // ruhig: now, and once more when what has just changed is painted as well. What went away in this
  // moment is still on the screen and would be missing from the answer.
  handlers.decke = message => {
    const before = paintedBoxes(),
      reply = list =>
        answer({
          art: 'decke',
          nr: message.nr,
          ok: true,
          decke: list.slice(0, 600),
          ruhig: !!message.ruhig,
        });
    if (!message.ruhig) return reply(before);
    let isDone = false;
    const finish = () => {
      if (isDone) return;
      isDone = true;
      const now = paintedBoxes(),
        old = new Map(before.map(([name, ...box]) => [name, box])),
        merged = now.map(([name, left, top, right, bottom]) => {
          const earlier = old.get(name);
          old.delete(name);
          return earlier
            ? [
                name,
                Math.min(left, earlier[0]),
                Math.min(top, earlier[1]),
                Math.max(right, earlier[2]),
                Math.max(bottom, earlier[3]),
              ]
            : [name, left, top, right, bottom];
        });
      reply([...merged, ...[...old].map(([name, box]) => ['-' + name, ...box])]);
    };
    requestAnimationFrame(() => requestAnimationFrame(finish));
    setTimeout(finish, 120);
  };
}
