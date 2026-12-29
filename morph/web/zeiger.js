// Shows who has the mouse. While Morph moves it, a thin skin of the figure's own substance
// surrounds the pointer, with a drop hanging below. When the user takes over, Morph goes on without
// the mouse or the task ends, the skin flows back into the figure. Off by default: [buehne] zeiger
// = true in einstellungen.toml turns it on. The Windows pointer itself is untouched: the skin only
// lies on the stage below it, so it also disappears if the program crashes. Driven by the messages
// for clicks and drags (tippe, zug), which arrive after the click, so it can never slow one down.
{
  // Outlines of arrow, hand and text cursor, relative to the hot spot; "perle" is for every other
  // pointer and while moving. All have the same number of points, so they morph into each other.
  const SHAPES = {
    pfeil:
      'M5 0.4C5.7 1.1 6.2 1.7 6.7 2.2C7.3 2.7 7.7 3.1 8.1 3.5C8.5 3.9 8.9 4.3 9.2 4.7C9.6 5 9.9 5.4 10.3 5.7C10.6 6.1 11 6.4 11.3 6.8C11.7 7.1 12.1 7.5 12.5 7.9C12.9 8.3 13.3 8.8 13.7 9.3C14 9.8 14.4 10.4 14.6 11C14.7 11.6 14.7 12.3 14.6 12.9C14.6 13.5 14.3 14.1 14.1 14.8C13.9 15.4 13.7 16 13.6 16.7C13.5 17.5 13.5 18.4 13.3 19.3C13.1 20.2 12.9 21.3 12.5 22.2C12 23.1 11.4 24 10.6 24.5C9.8 25.1 8.8 25.5 7.9 25.5C7 25.6 5.9 25.2 5 24.8C4.1 24.3 3.4 23.3 2.7 22.6C2 21.9 1.6 21.1 1 20.6C0.4 20.1 -0.1 19.9 -0.8 19.6C-1.4 19.3 -2.2 19.2 -2.9 18.9C-3.6 18.6 -4.4 18.2 -4.9 17.6C-5.4 17.1 -5.6 16.2 -5.9 15.5C-6.1 14.8 -6.2 14 -6.3 13.2C-6.4 12.5 -6.5 11.8 -6.5 11C-6.6 10.2 -6.5 9.5 -6.5 8.7C-6.5 7.9 -6.5 7.1 -6.5 6.2C-6.4 5.4 -6.3 4.5 -6.2 3.5C-6 2.6 -6 1.3 -5.6 0.4C-5.1 -0.4 -4.4 -1.3 -3.5 -1.8C-2.7 -2.3 -1.7 -2.7 -0.7 -2.7C0.3 -2.7 1.5 -2.3 2.5 -1.8C3.4 -1.3 4.3 -0.3 5 0.4Z',
    hand: 'M2.4 -2.4C3.3 -1.8 4.1 -0.5 4.7 0.5C5.3 1.4 5.5 2.7 5.9 3.5C6.4 4.2 6.7 4.5 7.2 4.8C7.7 5.2 8.3 5.2 8.9 5.5C9.4 5.8 10 6.1 10.6 6.5C11.3 6.9 12 7.2 12.7 7.7C13.4 8.2 14.2 8.8 14.7 9.5C15.2 10.3 15.5 11.1 15.7 12C15.9 12.9 15.9 13.8 15.9 14.7C15.9 15.6 15.8 16.6 15.6 17.5C15.4 18.4 15 19.3 14.5 20.1C14 20.9 13.5 21.8 12.8 22.4C12.1 23 11.2 23.4 10.4 23.9C9.6 24.4 8.8 25 8 25.5C7.2 26 6.3 26.7 5.4 27C4.5 27.4 3.4 27.8 2.4 27.7C1.4 27.7 0.3 27.3 -0.5 26.8C-1.4 26.3 -2.3 25.6 -2.9 24.9C-3.6 24.2 -4.1 23.3 -4.6 22.5C-5.1 21.7 -5.4 20.9 -5.7 20.1C-6.1 19.4 -6.3 18.7 -6.6 18C-6.9 17.3 -7.2 16.8 -7.5 16.1C-7.8 15.5 -8.1 14.8 -8.3 14.1C-8.4 13.4 -8.5 12.7 -8.4 12C-8.3 11.3 -8 10.6 -7.6 10C-7.3 9.4 -6.7 8.9 -6.4 8.4C-6 7.8 -5.6 7.4 -5.4 6.8C-5.2 6.1 -5.2 5.5 -5.2 4.4C-5.2 3.3 -5.9 1.1 -5.6 0C-5.3 -1.1 -4.3 -1.7 -3.5 -2.2C-2.6 -2.7 -1.5 -2.8 -0.6 -2.8C0.4 -2.9 1.5 -2.9 2.4 -2.4Z',
    strich:
      'M0 -11.1C0.8 -11.1 1.8 -10.9 2.4 -10.1C3 -9.3 3.3 -7.6 3.5 -6.5C3.7 -5.4 3.6 -4.2 3.6 -3.4C3.6 -2.5 3.5 -2 3.5 -1.5C3.5 -1 3.5 -0.7 3.5 -0.4C3.6 0 3.7 0.2 3.7 0.5C3.7 0.7 3.7 1 3.7 1.3C3.7 1.5 3.7 1.8 3.7 2C3.7 2.2 3.7 2.5 3.7 2.7C3.7 3 3.7 3.2 3.7 3.5C3.7 3.8 3.7 4.1 3.7 4.5C3.8 4.9 3.9 5.3 4 6C4.1 6.7 4.5 7.7 4.5 8.7C4.5 9.7 4.4 10.9 4 11.8C3.7 12.6 3 13.4 2.4 13.9C1.7 14.4 0.8 14.8 0 14.8C-0.8 14.8 -1.7 14.4 -2.4 13.9C-3 13.4 -3.7 12.6 -4 11.8C-4.4 10.9 -4.5 9.7 -4.5 8.7C-4.5 7.7 -4.1 6.7 -4 6C-3.9 5.3 -3.8 4.9 -3.7 4.5C-3.7 4.1 -3.7 3.8 -3.7 3.5C-3.7 3.2 -3.7 3 -3.7 2.7C-3.7 2.5 -3.7 2.2 -3.7 2C-3.7 1.8 -3.7 1.5 -3.7 1.3C-3.7 1 -3.7 0.7 -3.7 0.5C-3.7 0.2 -3.6 0 -3.5 -0.4C-3.5 -0.7 -3.5 -1 -3.5 -1.5C-3.5 -2 -3.6 -2.5 -3.6 -3.4C-3.6 -4.2 -3.7 -5.4 -3.5 -6.5C-3.3 -7.6 -3 -9.3 -2.4 -10.1C-1.8 -10.9 -0.8 -11.1 0 -11.1Z',
    perle:
      'M9 12.6C9.3 12.6 9.6 12.7 9.9 12.7C10.1 12.8 10.4 12.8 10.7 12.9C10.9 13 11.2 13.2 11.4 13.3C11.7 13.5 11.9 13.7 12.1 13.9C12.2 14.2 12.4 14.4 12.5 14.7C12.6 14.9 12.8 15.1 12.9 15.4C13 15.7 13 15.9 13.1 16.2C13.2 16.5 13.3 16.7 13.3 17C13.3 17.3 13.2 17.5 13.1 17.8C13 18.1 13 18.3 12.9 18.6C12.8 18.9 12.6 19.1 12.5 19.3C12.4 19.6 12.2 19.8 12.1 20.1C11.9 20.3 11.7 20.5 11.4 20.7C11.2 20.8 10.9 21 10.7 21.1C10.4 21.2 10.1 21.2 9.9 21.3C9.6 21.3 9.3 21.4 9 21.4C8.7 21.4 8.4 21.3 8.1 21.3C7.9 21.2 7.6 21.2 7.3 21.1C7.1 21 6.8 20.8 6.6 20.7C6.3 20.5 6.1 20.3 5.9 20.1C5.8 19.8 5.6 19.6 5.5 19.3C5.4 19.1 5.2 18.9 5.1 18.6C5 18.3 5 18.1 4.9 17.8C4.9 17.5 4.8 17.3 4.8 17C4.8 16.7 4.9 16.5 4.9 16.2C5 15.9 5 15.7 5.1 15.4C5.2 15.1 5.4 14.9 5.5 14.7C5.6 14.4 5.8 14.2 5.9 13.9C6.1 13.7 6.3 13.5 6.6 13.3C6.8 13.2 7.1 13 7.3 12.9C7.6 12.8 7.9 12.8 8.1 12.7C8.4 12.7 8.7 12.6 9 12.6Z',
  };
  const skin = document.createElement('div'),
    SVG = 'http://www.w3.org/2000/svg',
    addSvg = (tag, attributes, parent) => {
      const element = document.createElementNS(SVG, tag);
      for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
      parent.append(element);
      return element;
    };
  skin.id = 'zeiger';
  skin.setAttribute('aria-hidden', 'true');
  const svg = addSvg('svg', { width: 1, height: 1 }, skin),
    gradient = addSvg('linearGradient', { id: 'zeigerhaut', x1: 0, y1: 0, x2: 0, y2: 1 }, svg);
  for (const position of ['oben', 'mitte', 'unten'])
    addSvg(
      'stop',
      { offset: { oben: 0, mitte: 0.62, unten: 1 }[position], class: position },
      gradient,
    );
  const body = addSvg('g', {}, svg),
    outline = addSvg('path', { class: 'haut' }, body),
    highlight = addSvg('ellipse', { class: 'glanz', rx: 1.5, ry: 0.75 }, body),
    HIGHLIGHT_AT = {
      pfeil: [5.2, 22.4],
      hand: [0.2, 24.6],
      strich: [-1.2, 11.4],
      perle: [7.4, 15.2],
    };
  const skinStyle = document.createElement('style');
  skinStyle.textContent = `
#zeiger{position:fixed;left:0;top:0;z-index:3;width:0;height:0;pointer-events:none;opacity:0;transition:opacity 110ms linear;--oben:rgba(24,33,40,.4);--mitte:rgba(20,30,36,.8);--saum:color-mix(in srgb,var(--mint) 80%,transparent)}
:root[data-tafel="hell"] #zeiger{--oben:rgba(255,255,255,.5);--mitte:color-mix(in srgb,var(--mint) 22%,rgba(255,255,255,.92));--saum:var(--mint)}
#zeiger.da{opacity:1} #zeiger.da.blind{opacity:0}
#zeiger svg{position:absolute;overflow:visible} #zeiger g{transform-box:fill-box;transform-origin:center} #zeiger .oben{stop-color:var(--oben)} #zeiger .mitte{stop-color:var(--mitte)} #zeiger .unten{stop-color:var(--mint)}
#zeiger .haut{fill:url(#zeigerhaut);stroke:var(--saum);stroke-width:1;stroke-linejoin:round;transition:d 170ms cubic-bezier(.3,.9,.3,1)}
#zeiger .glanz{fill:#fff;fill-opacity:.9;transition:transform 170ms cubic-bezier(.3,.9,.3,1)}
#zeiger.strich .oben{stop-opacity:.2} #zeiger.strich .mitte{stop-opacity:.5}`;
  document.head.append(skinStyle);
  document.body.append(skin);
  // without a click, scroll or drag for this long, Morph is working without the mouse
  const IDLE_MS = 4000;
  const NEAR_PX = 6,
    // NEAR_PX: moved further than this, the mouse belongs to the user. CENTER: the skin stretches
    // around it
    CENTER = { x: 6, y: 12 };
  let isEnabled = false,
    idleTimer = 0,
    placedAt = null,
    draggingUntil = 0,
    isMoving = false,
    lastFrame = 0,
    target = null,
    drop = { x: 0, y: 0, vx: 0, vy: 0 },
    shape = 'perle',
    size = 1,
    currentShape = '',
    wasClicked = false;
  function setShape(name) {
    if (name === currentShape) return;
    currentShape = name;
    outline.style.setProperty('d', `path("${SHAPES[name]}")`);
    highlight.style.transform = `translate(${HIGHLIGHT_AT[name][0]}px,${HIGHLIGHT_AT[name][1]}px) rotate(-24deg)`;
    skin.classList.toggle('strich', name === 'strich');
  }
  // A click: contract briefly.
  function squeeze() {
    wasClicked = false;
    if (!reducedMotion)
      body.animate(
        [{ scale: 1 }, { scale: 0.8, offset: 0.3 }, { scale: 1.06, offset: 0.68 }, { scale: 1 }],
        { duration: 300, easing: 'ease-out' },
      );
  }
  function draw() {
    const speed = Math.hypot(drop.vx, drop.vy),
      stretch = Math.min(speed / 2600, 1.3),
      angle = Math.atan2(drop.vy, drop.vx).toFixed(3),
      centerX = CENTER.x * size,
      centerY = CENTER.y * size; // stretches in flight and gets thinner
    skin.style.transform = `translate(${drop.x.toFixed(1)}px,${drop.y.toFixed(1)}px)`;
    svg.style.transform =
      (stretch > 0.02
        ? `translate(${centerX}px,${centerY}px) rotate(${angle}rad) scale(${(1 + stretch).toFixed(3)},${(1 / (1 + stretch * 0.7)).toFixed(3)}) rotate(${-angle}rad) translate(${-centerX}px,${-centerY}px) `
        : '') + `scale(${size})`;
  }
  function onFrame(now) {
    const dt = Math.min((now - lastFrame) / 1000 || 0.016, 0.034);
    lastFrame = now;
    const isGoingHome = target === 'heim',
      goal = isGoingHome ? { x: figureAt.x - CENTER.x, y: figureAt.y - CENTER.y } : target;
    if (!goal) {
      isMoving = false;
      return;
    }
    for (let i = 0; i < 3; i++) {
      const step = dt / 3;
      drop.vx += ((goal.x - drop.x) * 620 - drop.vx * 44) * step;
      drop.vy += ((goal.y - drop.y) * 620 - drop.vy * 44) * step;
      drop.x += drop.vx * step;
      drop.y += drop.vy * step;
    }
    const distance = Math.hypot(goal.x - drop.x, goal.y - drop.y);
    // Back inside the figure.
    if (isGoingHome && distance < 26) {
      hide();
      isMoving = false;
      return;
    }
    setShape(isGoingHome || distance > 46 ? 'perle' : shape);
    if (wasClicked && distance < 14) squeeze(); // a drop on the way, the pointer's shape just before the goal
    if (distance < 0.4 && Math.hypot(drop.vx, drop.vy) < 6) {
      Object.assign(drop, { x: goal.x, y: goal.y, vx: 0, vy: 0 });
      isMoving = isGoingHome;
    }
    draw();
    if (isMoving) requestAnimationFrame(onFrame); // no frames while it rests around the pointer
  }
  function startMoving() {
    if (!isMoving) {
      isMoving = true;
      lastFrame = performance.now();
      requestAnimationFrame(onFrame);
    }
  }
  function moveTo(x, y) {
    // Morph has just put the mouse here (real pixels).
    if (!isEnabled || isAsleep) return;
    const [pageX, pageY] = toPage(x, y);
    // on the other screen
    if (pageX < 0 || pageY < 0 || pageX > innerWidth || pageY > innerHeight) return hide();
    placedAt = { x: pageX, y: pageY };
    target = placedAt;
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      if (placedAt) returnHome();
    }, IDLE_MS);
    // It detaches from the figure.
    if (!skin.classList.contains('da')) {
      Object.assign(drop, { x: figureAt.x - CENTER.x, y: figureAt.y - CENTER.y, vx: 0, vy: 0 });
      setShape('perle');
    }
    if (reducedMotion) {
      Object.assign(drop, target);
      setShape(shape);
    }
    draw();
    skin.classList.add('da');
    if (!reducedMotion) startMoving();
  }
  function hide() {
    clearTimeout(idleTimer);
    placedAt = target = null;
    draggingUntil = 0;
    wasClicked = false;
    skin.classList.remove('da');
  }
  function returnHome() {
    placedAt = null;
    draggingUntil = 0;
    wasClicked = false;
    skin.classList.remove('blind');
    if (reducedMotion) hide();
    else {
      target = 'heim';
      startMoving();
    }
  }
  const previous = { ...handlers },
    extend = (kind, handler) => {
      handlers[kind] = message => {
        previous[kind](message);
        handler(message);
      };
    };
  let lastScreen = '';
  extend('tippe', message => {
    wasClicked = true;
    moveTo(message.x, message.y);
  });
  // The mouse is still on its way there.
  extend('zug', message => {
    moveTo(message.x2, message.y2);
    draggingUntil = performance.now() + 1500;
  });
  extend('maus', message => {
    // Windows shows another pointer.
    if (message.form) {
      shape = SHAPES[message.form] ? message.form : 'perle';
      size = +message.gross || 1;
      if (placedAt) {
        skin.classList.toggle('blind', message.form === 'weg');
        if (!isMoving) {
          setShape(shape);
          draw();
        }
      }
    }
    if (!placedAt) return;
    const isThere = Math.hypot(pointer.x - placedAt.x, pointer.y - placedAt.y) <= NEAR_PX;
    if (isThere) draggingUntil = 0;
    else if (performance.now() > draggingUntil) returnHome(); // somewhere else: the user has moved it
  });
  extend('arbeit', message => {
    if (!message.an && placedAt) returnHome();
  });
  extend('schlaf', message => {
    if (message.an) hide();
  });
  extend('schirm', () => {
    if (screenKey() !== lastScreen) hide();
    lastScreen = screenKey();
  });
  // an: from the settings. x, y: scrolling and pointing, which have no message of their own.
  handlers.zeiger = message => {
    if ('an' in message) {
      isEnabled = !!message.an;
      if (!isEnabled) hide();
    } else moveTo(message.x, message.y);
  };
}
