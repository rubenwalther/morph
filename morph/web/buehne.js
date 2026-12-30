// The stage: figure, speech bubble, draft card and drawings above the whole screen. It only shows,
// it never acts. All commands arrive in real pixels and are converted to page pixels here. Text
// only goes in through textContent.
const $ = id => document.getElementById(id),
  NS = 'http://www.w3.org/2000/svg';
const figure = $('figur'),
  blob = figure.querySelector('dirigent-blob'),
  bubble = $('blase'),
  card = $('karte'),
  drawings = $('tafel');
let activeBody = blob,
  // activeBody: who gets the movement. figuren.js puts in the liquid body if the graphics card
  // plays along.
  penGrip = null;
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
let currentScreen = { links: 0, oben: 0 },
  figureAt = { x: innerWidth - 110, y: innerHeight - 130, vx: 0, vy: 0 };
// How large the figure is (setting [buehne] figur, set by bedienung.js). While drawing and at the
// board it is always equally small, there 1 counts: its tip points exactly at the spot.
let figureScale = 1;
const drawnScale = () => (figure.classList.contains('klein') ? 1 : figureScale),
  // edgeMargin: how far its centre stays away from the edge of the screen
  edgeMargin = () => 56 * Math.max(1, figureScale);
// are its buttons open all around it (bedienung.js)? Then sentence and card move further away
let areButtonsOpen = false;
let figureGoal = { x: figureAt.x, y: figureAt.y },
  figureState = 'idle',
  isAnimating = false,
  lastFrame = 0,
  pointer = { x: -999, y: -999 },
  // rawPointer: the pointer in real pixels as it arrived. If the stage moves, the new place follows
  // from it at once
  rawPointer = null;
let drawingQueue = Promise.resolve(),
  chapter = 0,
  homeTimer = 0,
  bubbleTimer = 0,
  isAsleep = false;
// Aurora (aurora_buehne.js) flies by herself and has a home above the taskbar. Without her flight
// is empty and the spring in frame() guides the figure.
let flight = null,
  isDragged = () => false,
  // isDragged: the user is dragging her right now. refitSize: another body needs the same size
  // (both bedienung.js)
  refitSize = () => {};
const taskbars = new Map(),
  // per screen: where the taskbar begins and whether something fills everything there (stage.py,
  // only told to her)
  taskbar = () => taskbars.get(screenKey()) || {};
const floorY = () => {
    if (!flight) return innerHeight - taskbarHeight();
    const y = Number.isFinite(taskbar().unten) ? toPage(0, taskbar().unten)[1] : innerHeight;
    return y > innerHeight * 0.5 && y < innerHeight ? y : innerHeight;
  },
  isFullscreen = () => !!flight && !!taskbar().voll;
const FADE_MS = 60000; // drawings fade after a minute if the main program says nothing else
// element -> its timer; cleared when wiping, otherwise the timer would keep the drawing in memory
// for up to a day
const fadeTimers = new Map();
function fadeLater(element, ms) {
  element.visibleUntil = performance.now() + (ms || FADE_MS);
  fadeTimers.set(
    element,
    setTimeout(() => {
      fadeTimers.delete(element);
      element.classList.add('weg');
      element.classList.remove('da');
      setTimeout(() => element.remove(), 300);
    }, ms || FADE_MS),
  );
}
// What bubble and figure should not cover: its drawings, their labels and the user's circles.
function obstacles() {
  return [
    ...drawings.querySelectorAll('g:not(.weg):not(.fremd):not(.zeiger)'),
    ...document.querySelectorAll(
      '.brett:not(.weg):not(.fremd), .schild.da:not(.fremd), #chips.da .chip, #arbeit.an #arbeitsschild, #stoppuhr.da, #prompt.da, #zettel:not(.aus) .zettelkarte:not(.weg)',
    ),
  ]
    .map(element => element.getBoundingClientRect())
    .concat(markObstacles())
    .filter(box => box.width > 0 && box.height > 0);
}
function overlapArea(left, top, width, height, obstacles) {
  return obstacles.reduce(
    (sum, box) =>
      sum +
      Math.max(0, Math.min(left + width, box.right) - Math.max(left, box.left)) *
        Math.max(0, Math.min(top + height, box.bottom) - Math.max(top, box.top)),
    0,
  );
}

const toPage = (x, y) => [
  (x - currentScreen.links) / devicePixelRatio,
  (y - currentScreen.oben) / devicePixelRatio,
];
// The stage always lies on the screen it is working on. Drawings belong to their screen: when the
// stage changes, they disappear until it is back there (otherwise a list would suddenly stand on
// the other screen). Moving (stage.py): "umzug" hides everything and finishes what is just being
// drawn, still at the old place. Then the window moves, "passt" reports when it has the size and
// scaling of the new screen, and "schirm" shows what belongs there.
let movingFrom = null; // while it is moving: how large it was before
// only once what counts now is painted
const nextPaint = () =>
  new Promise(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(resolve));
    setTimeout(resolve, 120);
  });
function startMove(message) {
  movingFrom = movingFrom || [innerWidth, innerHeight];
  movePen();
  document.body.style.opacity = '0';
  Promise.race([Promise.all([drawingQueue, nextPaint()]), wait(1200)]).then(() =>
    answer({ art: 'umzug', nr: message.nr, ok: true }),
  );
}
function reportFit(message) {
  const fits = () =>
      Math.abs(innerWidth * devicePixelRatio - message.breite) < 4 &&
      Math.abs(innerHeight * devicePixelRatio - message.hoehe) < 6,
    until = performance.now() + 700;
  const check = () => {
    if (fits() || performance.now() > until) answer({ art: 'passt', nr: message.nr, ok: fits() });
    else setTimeout(check, 12);
  };
  check();
}
function arrive() {
  // The figure stands at once where it stood on the old screen instead of flying over.
  if (!movingFrom) return;
  const [width, height] = movingFrom;
  movingFrom = null;
  document.body.style.opacity = '';
  const margin = edgeMargin();
  figureAt = {
    x: clamp((figureAt.x / width) * innerWidth, margin, innerWidth - margin),
    y: clamp((figureAt.y / height) * innerHeight, margin, innerHeight - margin),
    vx: 0,
    vy: 0,
  };
  figureGoal = { x: figureAt.x, y: figureAt.y };
  trailPoints = [];
  trail.setAttribute('d', '');
  applyPosition(); // its trail stays behind as well
  for (const element of placements.keys())
    if (element.classList.contains('da')) placeBeside(element, true);
}
const screenKey = () => `${currentScreen.links},${currentScreen.oben}`,
  updatePointer = () => {
    if (rawPointer) {
      const [x, y] = toPage(...rawPointer);
      pointer = { x, y };
    }
  };
function showOnlyHere() {
  for (const element of [...drawings.children, ...document.querySelectorAll('.schild, .brett')])
    if (element.dataset.schirm)
      element.classList.toggle('fremd', element.dataset.schirm !== screenKey());
  drawings.querySelectorAll('.nutzer').forEach(placeStroke);
}
const clamp = (value, min, max) => Math.min(Math.max(value, min), Math.max(min, max));
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

function frame(now) {
  const dt = Math.min((now - lastFrame) / 1000 || 0.016, 0.034);
  lastFrame = now;
  if (flight) {
    /* she moves at her own pace */
  } else if (penGrip) {
    // It is drawing: its tip stays on the ink, only the way to the next stroke is soft.
    const decay = Math.exp(-dt * 38);
    penGrip.dx *= decay;
    penGrip.dy *= decay;
    figureAt = { x: penGrip.x + penGrip.dx, y: penGrip.y + penGrip.dy, vx: 0, vy: 0 };
  } else if (!isInTransit())
    for (let i = 0; i < 2; i++) {
      // A damped spring with a short overshoot. If the figure enters or leaves the edge, morph.js
      // guides it (MorphHideout).
      const step = dt / 2;
      figureAt.vx += ((figureGoal.x - figureAt.x) * 190 - figureAt.vx * 22) * step;
      figureAt.vy += ((figureGoal.y - figureAt.y) * 190 - figureAt.vy * 22) * step;
      figureAt.x += figureAt.vx * step;
      figureAt.y += figureAt.vy * step;
    }
  isAnimating = flight
    ? flight.isFlying || isInTransit()
    : penGrip
      ? Math.hypot(penGrip.dx, penGrip.dy) > 0.3
      : !isInTransit() &&
        (Math.hypot(figureGoal.x - figureAt.x, figureGoal.y - figureAt.y) > 0.3 ||
          Math.hypot(figureAt.vx, figureAt.vy) > 3);
  if (!flight && !isAnimating && !penGrip && !isInTransit()) {
    figureAt.x = figureGoal.x;
    figureAt.y = figureGoal.y;
    figureAt.vx = figureAt.vy = 0;
    if (restMode === 'weg' && !isGone()) onGone();
  }
  // the drop gets longer in flight and sloshes when landing
  if (!flight && !isInTransit()) activeBody.flow(figureAt.vx, figureAt.vy);
  const areTextsMoving = moveTexts(dt);
  applyPosition();
  drawTrail(now);
  isAnimating = isAnimating || areTextsMoving;
  if (isAnimating) requestAnimationFrame(frame); // otherwise everything stands still and costs nothing
}
// Trail of light in fast flight: a narrowing tail of the last 95 ms.
const trailSvg = document.createElementNS(NS, 'svg'),
  trail = document.createElementNS(NS, 'path');
trailSvg.id = 'spur';
trailSvg.setAttribute('aria-hidden', 'true');
document.body.append(trailSvg);
const trailGradient = document.createElementNS(NS, 'linearGradient');
trailGradient.id = 'sv';
trailGradient.setAttribute('gradientUnits', 'userSpaceOnUse');
for (const [offset, opacity] of [
  [0, 0],
  [1, 0.2],
]) {
  const stop = document.createElementNS(NS, 'stop');
  stop.setAttribute('offset', offset);
  stop.setAttribute('stop-color', 'currentColor');
  stop.setAttribute('stop-opacity', opacity);
  trailGradient.append(stop);
}
trail.setAttribute('fill', 'url(#sv)');
trailSvg.append(trailGradient, trail);
let trailPoints = [];
function drawTrail(now) {
  if (Math.hypot(figureAt.vx, figureAt.vy) > 700)
    trailPoints.push([figureAt.x, figureAt.y + 6, now]);
  if (!trailPoints.length) return;
  trailPoints = isAnimating ? trailPoints.filter(point => now - point[2] < 95) : [];
  if (trailPoints.length < 3) return trail.setAttribute('d', '');
  trailSvg.setAttribute(
    'class',
    figureState === 'confirm' ? 'gelb' : figureState === 'error' ? 'rot' : '',
  );
  const outbound = [],
    inbound = [],
    count = trailPoints.length;
  for (let i = 0; i < count; i++) {
    const before = trailPoints[Math.max(i - 1, 0)],
      after = trailPoints[Math.min(i + 1, count - 1)],
      angle = Math.atan2(after[1] - before[1], after[0] - before[0]) + Math.PI / 2,
      halfWidth = 15 * (i / (count - 1)) ** 1.3;
    outbound.push([
      trailPoints[i][0] + Math.cos(angle) * halfWidth,
      trailPoints[i][1] + Math.sin(angle) * halfWidth,
    ]);
    inbound.unshift([
      trailPoints[i][0] - Math.cos(angle) * halfWidth,
      trailPoints[i][1] - Math.sin(angle) * halfWidth,
    ]);
  }
  for (const [name, value] of [
    ['x1', trailPoints[0][0]],
    ['y1', trailPoints[0][1]],
    ['x2', trailPoints[count - 1][0]],
    ['y2', trailPoints[count - 1][1]],
  ])
    trailGradient.setAttribute(name, value.toFixed(1));
  trail.setAttribute('d', smoothClosed([...outbound, ...inbound]));
}
function applyPosition() {
  const [x, y] = peekAt || [figureAt.x, figureAt.y];
  figure.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
  if (whereTimer || !isAnimating) reportWhere();
}
// Add-ons (morph/addons.py) run in a window of their own and know nothing of this page. While
// one is running the page says where the figure's body is, otherwise only where it came to rest: so
// Claude knows what it covers (schirme.figur_text). keepsDistance: something is happening around
// it, its sentence moves away. If it is in the edge, a moment (abstand) comes out there without it.
// r is half the edge of its box (120 points), as the contract says. besideSize: how much space an
// add-on needs next to it, on the side with more space; bubble and card move to where nothing is.
let whereTimer = 0,
  whereRetry = 0,
  lastWhere = '',
  lastWhereAt = 0,
  keepsDistance = false,
  besideSize = null;
const besideBox = () => {
  if (!besideSize) return [];
  const scale = drawnScale(),
    [width, height] = besideSize,
    left =
      figureGoal.x > innerWidth / 2 ? figureGoal.x - 36 * scale - width : figureGoal.x + 36 * scale,
    top = clamp(figureGoal.y - height / 2, 0, Math.max(0, innerHeight - height));
  return [{ left, right: left + width, top, bottom: top + height, width, height }];
};
function reportWhere() {
  const scale = figure.classList.contains('klein') ? 0.62 : figureScale,
    [x, y] =
      keepsDistance && restMode === 'weg' ? [fromEdge(54), hideSpot.y] : [figureAt.x, figureAt.y],
    payload = JSON.stringify({
      x: +x.toFixed(1),
      y: +y.toFixed(1),
      r: +(60 * scale).toFixed(1),
      dpr: devicePixelRatio,
    }),
    here = screenKey() + payload,
    now = performance.now();
  if (here === lastWhere) return; // the same spot on another screen is another place
  // only just reported: once more in a moment, otherwise nobody would learn where it came to rest
  if (now - lastWhereAt < 30) {
    if (!whereTimer && !whereRetry)
      whereRetry = setTimeout(() => {
        whereRetry = 0;
        if (!isAnimating) reportWhere();
      }, 40);
    return;
  }
  lastWhere = here;
  lastWhereAt = now;
  console.log('WO:' + payload);
}
// Bubble and card hang on the figure as if on a rubber band: their place is chosen for the end of
// the flight, and they glide there. Choosing anew for every image made the bubble jump to the other
// side in mid-flight.
let isTeaching = false,
  freshBoard = null; // the board of the current task: the sentence about it stands below
function setTeaching(isOn) {
  isTeaching = !!isOn;
  updateSmall();
  if (bubble.classList.contains('da')) placeBeside(bubble);
}
// next to a board or a magnifier there is no other place without covering text: there it makes
// itself small
let isCramped = false;
let isAtSeat = false,
  isWatching = () => false,
  // Does it sit at the upper edge while watching, where there is hardly any space? Is it watching
  // at all? And the user has just dragged it away from there (schauen.js).
  onDraggedAway = () => {};
// in the edge it is as large as usual; while it goes in or comes out it stays as it is
function updateSmall() {
  if (!isInTransit())
    figure.classList.toggle(
      'klein',
      restMode === 'klein' ||
        (restMode !== 'weg' &&
          ((isTeaching && (!flight || flight.isOut)) ||
            isAtSeat ||
            isCramped ||
            penTip.classList.contains('an') ||
            (!!flight && flight.isDrawing))),
    );
}
// Small and unobtrusive, or gone completely.
// restMode: '' it stands there as always; 'klein' small, pale and still at the edge; 'weg'
// dissolved in the edge, nothing is to be seen. Sent away (isSentAway, dirigent/screens.py) it
// stays so until it is called, even while it works. It becomes small by itself if that is the
// setting (alwaysSmall) or an add-on wants calm (isQuiet, such as focus). If it has something to
// say, it comes out there, says it and goes again.
// If the mouse is exactly where it hides at the edge, it bulges out a little (the dome). A click on
// it calls the figure, and it can be pulled out with the mouse (bedienung.js). The movement is in
// morph.js (MorphHideout). The drawn drop, and everyone who has switched animations off, gets a
// plain fade.
// hideSpot: the place at the edge, x and y in page pixels; isLeft and fromEdge also count when it
// is at the top or bottom.
let isLent = false,
  // During a reflex the stage is on this screen while the figure is somewhere else
  // (dirigent/screens.py, zeichen_bei): it does not come along, only the signs do. beforeLending:
  // how it stood or hid there
  beforeLending = null;
// The figure stands at the practice card on the other screen (reflexe.js): what it does and says it
// shows there. So long it does not come out here, otherwise there would be two.
let isOnOtherScreen = false;
let isSentAway = false,
  awayMode = 'klein',
  stopEdges = {},
  alwaysSmall = false,
  isQuiet = false,
  quietFrom = 0,
  restMode = '',
  hideSpot = { edge: 'rechts', isLeft: false, x: 0, y: 0 },
  ignoredState = '',
  ignoresCard = false,
  restTimer = 0,
  domeTimer = 0,
  isDomeOut = false,
  fade = null,
  fadeTimer = 0,
  // ignoresCard: it went away while the card was there. The card stays where it is and does not
  // fetch the figure back
  isFadingOut = false;
let isSittingOnWindow = () => false,
  isInUse = () => false,
  isUserReading = () => false,
  hidePill = () => {},
  // Does it sit on a window while watching (schauen.js)? Does the user hold it or write next to it
  // (bedienung.js)? Is the mouse on its sentence (bedienung.js)? pillBox: the box of the pill while
  // watching, as long as it can be seen
  pillBox = () => null;
let hideout = null,
  // hideout: the liquid body in the edge (put in by figuren.js). peekAt: where the figure is
  // painted while it is gone; figureAt is outside then
  peekAt = null;
let isPointerTaken = () => false,
  onEdgeChange = () => {},
  // All from bedienung.js. Is there something below the mouse that takes precedence: card,
  // sentence, board, note? It goes in or comes out. It has come loose and hangs on the mouse.
  onEdgeFree = () => {};
const isInTransit = () => isFadingOut || (!!hideout && hideout.leads),
  // usesPlainFade: only fade in and out. Also on a screen in whose edge it does not hide at all
  usesPlainFade = () => reducedMotion || !hideout || isLent;
const dome = document.createElement('div');
dome.id = 'kuppe';
dome.setAttribute('aria-hidden', 'true');
dome.dataset.tue = JSON.stringify({ was: 'hervor' });
document.body.append(dome); // invisible: only the place that takes a click
const EDGE_NEAR = 3,
  EDGE_FAR = 34,
  EDGE_ALONG = 62,
  // Page pixels: it only bulges right at the edge, because a scroll bar is further inside; after
  // that it stays as long as the mouse is near. The mouse has to be there this long: passing by
  // does nothing.
  BULGE_MS = 90;
const DOME_DEPTH = 24,
  // The dome at the edge is this large at size 1, with some room: only here does it take clicks
  // (canGrab). Further away every click belongs to the window below.
  DOME_HALF_WIDTH = 38;
const isAway = () => isSentAway || isLent,
  wantedRest = () =>
    isLent
      ? 'weg'
      : isSentAway
        ? awayMode
        : isFullscreen()
          ? 'weg'
          : alwaysSmall || isQuiet
            ? 'klein'
            : '';
// At the board its sentence stands below it: for that it need not come out every time.
const teachesFromAway = () => isAway() && isTeaching;
const mustStayOut = () =>
  !isOnOtherScreen &&
  ((figureState !== ignoredState &&
    [
      'listening',
      'error',
      ...(teachesFromAway() ? [] : ['speaking']),
      ...(ignoresCard ? [] : ['confirm']),
    ].includes(figureState)) ||
    (bubble.classList.contains('da') &&
      !(teachesFromAway() && bubble.classList.contains('unterschrift'))) ||
    (card.classList.contains('da') && !ignoresCard) ||
    areButtonsOpen ||
    isInUse() ||
    (!isAway() &&
      ((figureState === 'thinking' && !isFullscreen()) ||
        (isTeaching && !isFullscreen()) ||
        !!penGrip ||
        isSittingOnWindow() ||
        (!!flight && (flight.isOut || flight.work.isOn)))));
function updateRest() {
  // After every change: should it come out, or may it go back?
  clearTimeout(restTimer);
  const wanted = wantedRest();
  if (!wanted || mustStayOut()) {
    if (restMode) comeOut();
    return;
  }
  if (restMode !== wanted)
    restTimer = setTimeout(
      () => retreat(wanted),
      isAway()
        ? 900
        : isFullscreen()
          ? 350
          : Math.max(2600, isQuiet ? quietFrom - performance.now() : 0),
    );
}
function chooseEdge(mode) {
  // a film fills the screen: she goes down where she lives
  if (mode === 'weg' && !isAway() && isFullscreen()) {
    const [x] = homeSpot();
    hideSpot = {
      edge: 'unten',
      isLeft: x < innerWidth / 2,
      x: clamp(x, 60, innerWidth - 60),
      y: innerHeight,
    };
    return placeDome();
  }
  // The nearest edge at which the mouse stops: between two screens the mouse would only pass
  // through and nobody would find the figure. It only goes up or down if a screen is next to it on
  // the left and on the right.
  const allowed = (stopEdges[screenKey()] || []).filter(side => mode === 'weg' || SIDES.has(side)),
    candidates = allowed.length ? allowed : [...SIDES],
    distance = {
      links: figureAt.x,
      rechts: innerWidth - figureAt.x,
      oben: figureAt.y,
      unten: innerHeight - figureAt.y,
    },
    edge = candidates.reduce((best, other) => (distance[other] < distance[best] ? other : best));
  hideSpot = SIDES.has(edge)
    ? {
        edge,
        isLeft: edge === 'links',
        x: edge === 'links' ? 0 : innerWidth,
        y: clamp(figureAt.y, 130, innerHeight - 150),
      }
    : {
        edge,
        isLeft: figureAt.x < innerWidth / 2,
        x: clamp(figureAt.x, 170, innerWidth - 170),
        y: edge === 'oben' ? 0 : innerHeight,
      };
  placeDome();
}
function placeDome() {
  const isVertical = SIDES.has(hideSpot.edge),
    depth = DOME_DEPTH * Math.max(1, figureScale),
    half = Math.min(DOME_HALF_WIDTH * Math.max(1, figureScale), 48),
    [left, top] = isVertical
      ? [hideSpot.isLeft ? 0 : innerWidth - depth, hideSpot.y - half]
      : [hideSpot.x - half, hideSpot.y ? innerHeight - depth : 0];
  Object.assign(dome.style, {
    left: left + 'px',
    top: top + 'px',
    width: (isVertical ? depth : 2 * half) + 'px',
    height: (isVertical ? 2 * half : depth) + 'px',
  });
}
const SIDES = new Set(['links', 'rechts']),
  fromEdge = distance =>
    SIDES.has(hideSpot.edge) ? (hideSpot.isLeft ? distance : innerWidth - distance) : hideSpot.x;
const outside = distance =>
  SIDES.has(hideSpot.edge)
    ? [fromEdge(-distance), hideSpot.y]
    : [hideSpot.x, hideSpot.y ? innerHeight + distance : -distance];
const restSpot = () =>
  restMode === 'weg'
    ? outside(90)
    : isAway()
      ? [fromEdge(34), innerHeight - 78]
      : flight
        ? homeSpot()
        : isQuiet
          ? [fromEdge(60), hideSpot.y]
          : preferredSpot() || [fromEdge(34), hideSpot.y]; // -78: above the taskbar
const frontSpot = () =>
  flight && !isAway()
    ? homeSpot()
    : [
        clamp(fromEdge(112 * Math.max(1, figureScale)), 112, innerWidth - 112),
        clamp(hideSpot.y, 130 * figureScale, innerHeight - 150 * figureScale),
      ]; // there it looks out
function retreat(mode) {
  releasePen();
  clearTimeout(homeTimer);
  // it is there already, or will be in a moment
  if (restMode === 'weg' && mode === 'weg') {
    if (isGone()) {
      chooseEdge(mode);
      onGone();
    }
    return;
  }
  const before = restMode,
    front = frontSpot();
  chooseEdge(mode);
  restMode = mode;
  if (before === 'weg') appear(front);
  figure.classList.toggle('abseits', mode === 'klein' || before === 'klein');
  if (mode !== 'weg') updateSmall();
  else if (!coveredBy) disappear();
  else if (flight) onGone();
  flyTo();
}
function comeOut() {
  const before = restMode,
    front = frontSpot();
  restMode = '';
  ignoresCard = false;
  figure.classList.remove('abseits');
  figureGoal = { x: front[0], y: front[1] };
  if (before === 'weg') appear(front);
  updateSmall();
  if (flight) {
    if (isInTransit()) return;
    if (before === 'weg') flight.appearAtHome();
    return flight.goHome(true);
  }
  flyTo(...front);
  if (figureState === 'idle' && !isAway()) goHome();
}
function disappear() {
  // If an add-on stands in its place (coveredBy), it glides out with it: nobody would see the
  // movement.
  if (!usesPlainFade()) return hideout.hide(hideSpot.edge, hideSpot.x, hideSpot.y);
  isFadingOut = true;
  fade = figure.animate(
    [{ opacity: figure.classList.contains('abseits') ? 0.55 : 1 }, { opacity: 0 }],
    { duration: 250, easing: 'ease-out', fill: 'forwards' },
  );
  fadeTimer = setTimeout(onGone, 260);
}
const isGone = () => figure.classList.contains('versteckt');
function stopFade() {
  isFadingOut = false;
  clearTimeout(fadeTimer);
  if (fade) fade.cancel();
  fade = null;
}
function onGone() {
  // From now on nothing of it is left. Its centre is outside, however far it went in.
  stopFade();
  const [x, y] = restSpot();
  figureAt = { x, y, vx: 0, vy: 0 };
  figureGoal = { x, y };
  trailPoints = [];
  trail.setAttribute('d', '');
  retractDome();
  figure.classList.add('versteckt');
  figure.classList.remove('abseits', 'kuppe');
  if (hideout) hideout.settle(hideSpot.edge, hideSpot.x, hideSpot.y);
  else peekAt = null;
  updateSmall();
  applyPosition();
  onEdgeChange();
}
function appear(goal) {
  // goal: from where it hides; without: as usual at once.
  const wasGone = isGone();
  stopFade();
  retractDome();
  figure.classList.remove('versteckt', 'kuppe');
  peekAt = null;
  if (goal && !usesPlainFade() && !coveredBy) return hideout.comeBack(...goal);
  if (hideout) hideout.detach();
  if (wasGone && goal && !coveredBy) {
    figureAt = { x: goal[0], y: goal[1], vx: 0, vy: 0 };
    applyPosition();
    if (!reducedMotion)
      fade = figure.animate([{ opacity: 0 }, { opacity: 1 }], {
        duration: 200,
        easing: 'ease-out',
      });
  }
  onEdgeChange();
}
function restoreSpot(before) {
  hideSpot = before.hideSpot;
  placeDome();
  restMode = before.restMode;
  if (restMode === 'weg') return onGone();
  appear();
  figureAt = { x: before.x, y: before.y, vx: 0, vy: 0 };
  figureGoal = { x: before.x, y: before.y };
  figure.classList.toggle('abseits', restMode === 'klein');
  updateSmall();
  applyPosition();
  if (flight) return flight.appearAtHome();
  if (figureState === 'idle') goHome();
}
// The dome: only where it hides, and only while the mouse is there.
function retractDome() {
  clearTimeout(domeTimer);
  domeTimer = 0;
  isDomeOut = false;
  dome.classList.remove('da');
}
// How far from its edge, and how far along the edge from its place.
function relativeToEdge(x, y) {
  const edge = hideSpot.edge;
  return SIDES.has(edge)
    ? [hideSpot.isLeft ? x : innerWidth - 1 - x, y - hideSpot.y]
    : [edge === 'oben' ? y : innerHeight - 1 - y, x - hideSpot.x];
}
function checkEdgePointer() {
  const [distance, along] = relativeToEdge(pointer.x, pointer.y),
    isNear =
      restMode === 'weg' &&
      isGone() &&
      !isLent &&
      !(isFullscreen() && !isAway()) &&
      !userStroke &&
      distance > -2 &&
      distance <= (isDomeOut ? EDGE_FAR : EDGE_NEAR) &&
      Math.abs(along) < EDGE_ALONG &&
      !isPointerTaken();
  if (!isNear) {
    if (isDomeOut || domeTimer) {
      retractDome();
      if (hideout) hideout.pointerAt();
      else if (peekAt) {
        peekAt = null;
        figure.classList.remove('kuppe');
        applyPosition();
      }
    }
    return;
  }
  if (isDomeOut) return hideout ? hideout.pointerAt(pointer.x, pointer.y) : undefined;
  if (!domeTimer) domeTimer = setTimeout(bulge, BULGE_MS);
}
function bulge() {
  domeTimer = 0;
  if (restMode !== 'weg') return;
  isDomeOut = true;
  dome.classList.add('da');
  // the drawn drop simply looks out a little
  if (hideout) hideout.pointerAt(pointer.x, pointer.y);
  else {
    peekAt = outside(20 * figureScale);
    figure.classList.add('kuppe');
    applyPosition();
    if (!reducedMotion)
      figure.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: 'ease-out' });
  }
  onEdgeChange();
}
const placements = new Map(
  [bubble, card].map(k => [
    k,
    { x: 0, y: 0, vx: 0, vy: 0, targetX: 0, targetY: 0, width: 0, height: 0, side: -1 },
  ]),
);
function moveTexts(dt) {
  let isMoving = false;
  for (const [element, placement] of placements) {
    if (!element.classList.contains('da')) continue;
    for (let i = 0; i < 2; i++) {
      const step = dt / 2;
      placement.vx += ((placement.targetX - placement.x) * 170 - placement.vx * 24) * step;
      placement.vy += ((placement.targetY - placement.y) * 170 - placement.vy * 24) * step;
      placement.x += placement.vx * step;
      placement.y += placement.vy * step;
    }
    if (
      Math.hypot(placement.targetX - placement.x, placement.targetY - placement.y) > 0.3 ||
      Math.hypot(placement.vx, placement.vy) > 3
    )
      isMoving = true;
    else {
      placement.x = placement.targetX;
      placement.y = placement.targetY;
      placement.vx = placement.vy = 0;
    }
    if (!element.classList.contains('unterschrift')) placeText(element, placement);
  }
  return isMoving;
}
function placeText(element, placement) {
  element.style.left = placement.x.toFixed(1) + 'px';
  element.style.top = placement.y.toFixed(1) + 'px';
  // The tongue (bubble and card) always points to the figure: right of it by default, otherwise
  // left, above or below.
  const isLeft = placement.x + placement.width <= figureAt.x - 40,
    isAbove = !isLeft && placement.y + placement.height <= figureAt.y - 40,
    isBelow = !isLeft && !isAbove && placement.y >= figureAt.y + 40;
  element.classList.toggle('links', isLeft);
  element.classList.toggle('oben', isAbove);
  element.classList.toggle('unten', isBelow);
}
function placeBeside(element, instantly) {
  let board =
    element !== bubble
      ? null
      : listBoards().findLast(
          candidate =>
            (isTeaching && candidate.board.classList.contains('lektion')) ||
            candidate.board === freshBoard,
        );
  element.classList.toggle('unterschrift', !!board);
  // no space above or below: next to the figure
  if (
    board &&
    !isTeaching &&
    board.bottom + 24 + element.offsetHeight > innerHeight &&
    board.top < 24 + element.offsetHeight
  ) {
    board = null;
    element.classList.remove('unterschrift');
  }
  element.classList.toggle('frage', !!board && /\?["»”]?\s*$/.test(element.textContent));
  if (board) {
    // Below the board, otherwise above; if two stand on top of each other, below or above both: the
    // sentence covers neither. It does not fly along.
    const placement = placements.get(element),
      width = (placement.width = element.offsetWidth),
      height = (placement.height = element.offsetHeight),
      x = clamp((board.left + board.right) / 2 - width / 2, 12, innerWidth - width - 12),
      boards = listBoards(),
      occupied = boards
        .map(other => ({
          left: other.left,
          right: other.right,
          top: other.top,
          bottom: other.bottom,
        }))
        .concat(
          lastBeside || flight
            ? [
                {
                  left: figureGoal.x - 40,
                  right: figureGoal.x + 40,
                  top: figureGoal.y - 36,
                  bottom: figureGoal.y + 36,
                },
              ]
            : [],
        );
    const tops = [
        board.bottom + 14,
        board.top - 14 - height,
        Math.max(...boards.map(other => other.bottom)) + 14,
        Math.min(...boards.map(other => other.top)) - 14 - height,
      ].map(y => clamp(y, 10, innerHeight - height - 10)),
      costs = tops.map(y => overlapArea(x, y, width, height, occupied));
    placement.x = placement.targetX = x;
    placement.y = placement.targetY = tops[costs.indexOf(Math.min(...costs))];
    placement.vx = placement.vy = 0;
    placement.side = -1;
    element.classList.remove('links', 'oben', 'unten');
    element.style.left = placement.x + 'px';
    element.style.top = placement.y + 'px';
    return;
  }
  // Right, left, above or below the figure: the place that covers the drawings least.
  const placement = placements.get(element),
    width = (placement.width = element.offsetWidth),
    height = (placement.height = element.offsetHeight),
    blocking = [...obstacles(), ...besideBox()],
    scale = drawnScale(),
    sideGap = areButtonsOpen || keepsDistance ? 118 * scale + 14 : 68 * scale,
    isAtHome = figure.classList.contains('daheim'),
    verticalGap = Math.max(
      areButtonsOpen || keepsDistance ? (isAtHome ? 122 : 88) * scale + 14 : 76 * scale,
      besideSize ? besideSize[1] / 2 + 32 : 0,
    );
  const bestSpot = (center, keepSide) => {
    const figureBox = {
      left: center.x - 62 * scale,
      right: center.x + 62 * scale,
      top: center.y - 62 * scale,
      bottom: center.y + 62 * scale,
    };
    // the figure counts three times: the text must never lie below it
    const occupied = [...blocking, figureBox, figureBox, figureBox];
    const spots = [
      [center.x + sideGap, center.y - height / 2],
      [center.x - sideGap - width, center.y - height / 2],
      [center.x - width / 2, center.y - verticalGap - height],
      [center.x - width / 2, center.y + verticalGap],
    ].map(([left, top]) => [
      clamp(left, 16, innerWidth - width - 16),
      clamp(top, 16, (isAtHome ? floorY() : innerHeight) - height - 16),
    ]);
    const costs = spots.map(([left, top]) => overlapArea(left, top, width, height, occupied)),
      // on the right rather left
      order = isAtHome ? [2, 1, 0, 3] : center.x >= innerWidth / 2 ? [1, 0, 2, 3] : [0, 1, 2, 3];
    let best = order[0];
    for (const side of order) if (costs[side] < costs[best] - 1) best = side;
    // stay on this side while hardly anything is covered there
    if (keepSide >= 0 && costs[keepSide] < costs[best] + 1500) best = keepSide;
    return [best, spots[best]];
  };
  // it appears where the figure is right now
  if (instantly) {
    const [side, [x, y]] = bestSpot(figureAt, -1);
    placement.side = side;
    placement.x = x;
    placement.y = y;
    placement.vx = placement.vy = 0;
  }
  const [side, [targetX, targetY]] = bestSpot(figureGoal, placement.side);
  // if it changes sides, it dives below the figure instead of covering the text
  if (!instantly && side + placement.side === 1 && !reducedMotion) placement.vy += 1000;
  placement.side = side;
  placement.targetX = targetX;
  placement.targetY = targetY;
  if (reducedMotion) {
    placement.x = targetX;
    placement.y = targetY;
    placement.vx = placement.vy = 0;
  }
  placeText(element, placement);
  startAnimation();
}
function cardSpot() {
  // When it asks something, it stands on the right, a little below the middle. If it or the card
  // would lie on the notes or the helpers there: left of the notes, below them, on the other side
  // or in the middle.
  const scale = Math.max(1, figureScale),
    x = innerWidth - 112 * scale,
    y = innerHeight * 0.6,
    boxes = selector =>
      [...document.querySelectorAll(selector)].map(element => element.getBoundingClientRect()),
    notes = boxes('#zettel:not(.aus) .zettelkarte:not(.weg)'),
    all = [...notes, ...boxes('#chips.da .chip')],
    width = card.offsetWidth,
    height = card.offsetHeight;
  const cardCost = ([x, y], blocking) =>
    overlapArea(
      clamp(
        x > innerWidth / 2 ? x - 68 * scale - width : x + 68 * scale,
        16,
        innerWidth - width - 16,
      ),
      clamp(y - height / 2, 16, innerHeight - height - 16),
      width,
      height,
      blocking,
    );
  const cost = spot => {
    const left = spot[0] - 46 * scale,
      top = spot[1] - 40 * scale,
      right = left + 92 * scale,
      bottom = top + 84 * scale;
    return (
      9 * overlapArea(left, top, right - left, bottom - top, all) +
      cardCost(spot, [...all, ...Array(9).fill({ left, top, right, bottom })])
    );
  };
  const besideNotes = clamp(Math.min(...notes.map(box => box.left)) - 60 * scale, 112 * scale, x),
    spot = [
      [x, y],
      [besideNotes, y],
      [x, innerHeight * 0.8],
      [112 * scale, y],
      [innerWidth / 2 + width / 2 + 68 * scale, y],
    ].reduce((best, candidate) => (cost(candidate) < cost(best) - 1 ? candidate : best));
  // if the card is too wide for that, the notes step back while it asks
  noteBoard.classList.toggle('unter', cardCost(spot, notes) >= 1);
  return spot;
}
function placeAll() {
  for (const element of placements.keys())
    if (element.classList.contains('da') && !(element === card && ignoresCard))
      placeBeside(element);
}
function startAnimation() {
  if (!isAnimating && !reducedMotion) {
    isAnimating = true;
    lastFrame = performance.now();
    requestAnimationFrame(frame);
  }
}
function moveBesideDrawing(elements) {
  // After drawing the figure goes next to the drawing, not onto it; if that is on a board, next to
  // the whole board.
  const parts = elements
    .map(element => element.getBoundingClientRect())
    .filter(box => box.width > 0);
  const boxes = parts.map(
    box =>
      listBoards()
        .map(board => ({
          left: board.left,
          top: board.top,
          right: board.right,
          bottom: board.bottom,
        }))
        .find(
          board =>
            board.left <= box.left + 8 &&
            board.right >= box.right - 8 &&
            board.top <= box.top + 8 &&
            board.bottom >= box.bottom - 8,
        ) || box,
  );
  if (!boxes.length) return;
  const left = Math.min(...boxes.map(box => box.left)),
    right = Math.max(...boxes.map(box => box.right)),
    top = Math.min(...boxes.map(box => box.top)),
    bottom = Math.max(...boxes.map(box => box.bottom)),
    middleX = (left + right) / 2,
    middleY = (top + bottom) / 2,
    scale = Math.max(1, drawnScale()),
    sideGap = 86 * scale,
    verticalGap = 80 * scale,
    margin = 70 * scale;
  // finished drawing: she does not live next to the board
  if (flight && !pointedMark && !(isTeaching && figureState !== 'idle') && !elements.isPointerOnly)
    return flight.goHome();
  if (hasContentMap()) return moveBesideWithoutText({ left, right, top, bottom });
  flyTo(
    ...findFreeSpot([
      [right + sideGap, middleY],
      [left - sideGap, middleY],
      [right + sideGap, bottom - 40],
      [left - sideGap, bottom - 40],
      [middleX, bottom + verticalGap],
      [middleX, top - verticalGap],
      [innerWidth - margin, innerHeight - 90 * scale],
      [margin, innerHeight - 90 * scale],
      [innerWidth - margin, verticalGap],
      [margin, verticalGap],
    ]),
  );
}
// What is below the stage (dirigent/board_spot.py, the same map that gives the board its place): 0
// to 9 per cell, from empty ground to text in the front window. Next to a board, a magnifier or an
// arrow the figure finds the free side with it. A new map alone does not make it fly: it only looks
// when it goes somewhere anyway.
let contentBelow = null,
  lastBeside = null; // lastBeside: next to which box it stood last, and where
const hasContentMap = () =>
  contentBelow &&
  contentBelow.links === currentScreen.links &&
  contentBelow.oben === currentScreen.oben;
function textBelow(left, top, width, height) {
  // This much text (in page pixels, weighted) would lie below this box.
  if (!hasContentMap()) return 0;
  const cellWidth = contentBelow.feld[0] / devicePixelRatio,
    cellHeight = contentBelow.feld[1] / devicePixelRatio,
    columns = contentBelow.spalten,
    rows = contentBelow.voll.length / columns;
  let sum = 0;
  for (
    let row = Math.max(Math.floor(top / cellHeight), 0);
    row < Math.min(Math.ceil((top + height) / cellHeight), rows);
    row++
  )
    for (
      let column = Math.max(Math.floor(left / cellWidth), 0);
      column < Math.min(Math.ceil((left + width) / cellWidth), columns);
      column++
    )
      sum +=
        (+contentBelow.voll[row * columns + column] / 9) *
        (Math.min(left + width, (column + 1) * cellWidth) - Math.max(left, column * cellWidth)) *
        (Math.min(top + height, (row + 1) * cellHeight) - Math.max(top, row * cellHeight));
  return sum;
}
function moveBesideWithoutText(box) {
  // Outside, above, below: the first place where it covers neither a drawing nor text; if there is
  // none, small and where the least is.
  const blocking = obstacles();
  if (bubble.classList.contains('da') && bubble.classList.contains('unterschrift'))
    blocking.push(bubble.getBoundingClientRect());
  const fromMiddle = (from, to, middle) => {
    const result = [middle];
    for (let offset = 40; middle - offset > from || middle + offset < to; offset += 40)
      result.push(
        ...[middle + offset, middle - offset].filter(value => value > from && value < to),
      );
    return result;
  };
  const spotsAround = (scale, extra) => {
    const sideGap = 86 * scale + extra,
      verticalGap = 80 * scale + extra,
      rows = fromMiddle(box.top + 30, box.bottom - 30, (box.top + box.bottom) / 2),
      columns = fromMiddle(box.left + 30, box.right - 30, (box.left + box.right) / 2);
    return [
      ...rows.map(at => [box.right + sideGap, at]),
      ...rows.map(at => [box.left - sideGap, at]),
      ...columns.map(at => [at, box.top - verticalGap]),
      ...columns
        .slice()
        .reverse()
        .map(at => [at, box.bottom + verticalGap]),
    ];
  };
  const costAt = ([x, y], scale) => {
      const area = [x - 46 * scale, y - 40 * scale, 92 * scale, 84 * scale];
      return [overlapArea(...area, blocking), textBelow(...area), area[2] * area[3]];
    },
    isGood = cost => cost[0] < 1 && cost[1] < 0.04 * cost[2];
  const isSame =
    lastBeside &&
    ['left', 'right', 'top', 'bottom'].every(
      side => Math.abs(lastBeside.box[side] - box[side]) < 6,
    );
  // it is next to it already and covers no drawing: it stays, whatever changes below
  if (isSame && costAt(lastBeside.spot, lastBeside.scale)[0] < 1)
    return goBeside(lastBeside.spot, lastBeside.scale, box);
  const isSmall = isTeaching || isAtSeat;
  let best = null,
    lowest = Infinity;
  for (const [scale, extra] of [
    ...(isSmall ? [] : [[figureScale, 0]]),
    [SMALL_SCALE, 0],
    [SMALL_SCALE, 40],
    [SMALL_SCALE, 80],
    [SMALL_SCALE, 120],
    [SMALL_SCALE, 160],
  ]) {
    // finally a little further away, for example into the gap between two windows
    const margin = scale === SMALL_SCALE ? 34 : edgeMargin(),
      all = spotsAround(scale, extra).map(([x, y]) => [
        clamp(x, margin, innerWidth - margin),
        clamp(y, margin, innerHeight - margin),
      ]),
      free = all.find(spot => isGood(costAt(spot, scale)));
    if (free) return goBeside(free, scale, box);
    if (scale === SMALL_SCALE && !extra)
      for (const spot of all) {
        const cost = costAt(spot, scale),
          total = 6 * cost[0] + cost[1];
        if (total < lowest - 1) {
          lowest = total;
          best = spot;
        }
      }
  }
  goBeside(best, SMALL_SCALE, box);
}
function goBeside(spot, scale, box) {
  lastBeside = { box, spot, scale };
  if (isCramped !== (scale === SMALL_SCALE)) {
    isCramped = scale === SMALL_SCALE;
    updateSmall();
  }
  flyTo(...spot);
}
function endCramped() {
  lastBeside = null;
  if (isCramped) {
    isCramped = false;
    updateSmall();
  }
}
function findFreeSpot(spots, avoidsText) {
  // The first place where the figure covers nothing, otherwise the one where it covers least.
  // avoidsText: not on text either (only what counted a moment ago).
  const blocking = obstacles(),
    margin = edgeMargin(),
    scale = drawnScale();
  let best = spots[0],
    lowest = Infinity;
  for (const [x, y] of spots) {
    const clampedX = clamp(x, margin, innerWidth - margin),
      clampedY = clamp(y, margin, innerHeight - margin),
      area = [clampedX - 46 * scale, clampedY - 40 * scale, 92 * scale, 84 * scale],
      cost =
        overlapArea(...area, blocking) * (avoidsText ? 6 : 1) +
        (avoidsText ? textBelow(...area) : 0);
    if (cost < lowest - 1) {
      lowest = cost;
      best = [clampedX, clampedY];
    }
  }
  return best;
}
let lastPlacedAt = 0,
  // pointedMark: number of the mark the figure is pointing at with its tip (marken.js)
  pointedMark = '';
function flyTo(x, y, closest) {
  // closest: how near to the edge it may go this time, at the mouse right up to it.
  // how it gets there is above
  if (restMode === 'weg' && !coveredBy) {
    [x, y] = restSpot();
    figureGoal = { x, y };
    return placeAll();
  }
  if (flight && !isDragged() && (restMode || isAway())) return flight.goHome(true);
  if (restMode) [x, y] = restSpot();
  else if (isAway()) [x, y] = frontSpot();
  const margin =
      closest ??
      (restMode === 'weg' ? -90 : restMode ? 30 : isAtSeat ? 24 : isCramped ? 34 : edgeMargin()),
    next = { x: clamp(x, margin, innerWidth - margin), y: clamp(y, margin, innerHeight - margin) };
  const dx = next.x - figureAt.x,
    dy = next.y - figureAt.y,
    distance = Math.hypot(dx, dy),
    jump = Math.hypot(next.x - figureGoal.x, next.y - figureGoal.y);
  // she knows how near to the edge she may go: without a taskbar she lives closer to it
  if (flight) return isDragged() ? flight.hold(next.x, next.y) : flight.flyTo(x, y);
  figureGoal = next;
  if (reducedMotion) {
    figureAt = { ...figureGoal, vx: 0, vy: 0 };
    if (restMode === 'weg') onGone();
    applyPosition();
    return placeAll();
  }
  if (distance > 220 && jump > 220) {
    // Long ways in a light bow, arched upwards; while drawing it follows the pen without a bow.
    const bow = (dx >= 0 ? 1 : -1) * 2.2;
    figureAt.vx += dy * bow;
    figureAt.vy -= dx * bow;
  }
  // While drawing, a new target arrives with every image: the bubble's place need not be found anew
  // each time.
  const now = performance.now();
  if (jump > 40 || now - lastPlacedAt > 120) {
    lastPlacedAt = now;
    placeAll();
  }
  startAnimation();
}
// Next to the target, not onto it: one has to see what it is about.
const TIP_OFFSET = [-50, 44],
  // while drawing: how far its tip reaches from the centre (page pixels at full size), and how
  // small it is then (figuren.css)
  SMALL_SCALE = 0.62;
function guidePen(x, y, besideX, besideY) {
  // The ink flows at x, y. The old drop floats next to it (besideX, besideY), the liquid one has
  // its tip on it.
  if (activeBody === blob || reducedMotion || isAway() || isInTransit())
    return flyTo(besideX, besideY);
  const centerX = x - TIP_OFFSET[0] * SMALL_SCALE,
    centerY = y - TIP_OFFSET[1] * SMALL_SCALE;
  if (flight) {
    penGrip = { x: centerX, y: centerY, dx: 0, dy: 0 };
    figureGoal = { x: centerX, y: centerY };
    return flight.leadInk(centerX, centerY);
  }
  if (!penGrip) activeBody.pointTo(...TIP_OFFSET);
  if (!penGrip || Math.hypot(centerX - penGrip.x, centerY - penGrip.y) > 28)
    penGrip = { dx: figureAt.x - centerX, dy: figureAt.y - centerY };
  penGrip.x = centerX;
  penGrip.y = centerY;
  figureGoal = { x: centerX, y: centerY };
  figureAt.x = centerX + penGrip.dx;
  figureAt.y = centerY + penGrip.dy;
  applyPosition();
  startAnimation();
}
function releasePen() {
  if (penGrip) {
    penGrip = null;
    activeBody.pointTo();
    if (flight) flight.stopInk();
  }
}
function goNextTo(x, y, isExplaining) {
  if (flight && !isAway()) return flight.pointAt(x, y, isExplaining);
  endCramped();
  flyTo(x + (x > innerWidth - 170 ? -90 : 90), y + (y > innerHeight - 170 ? -72 : 72));
}
// Resting place: the edge near the last work, away from the mouse. If the user dragged the figure
// somewhere (bedienung.js), then there.
let ownSpot = null,
  ownSpotScreen = null,
  // Set by bedienung.js. ownSpot: as a share of the screen; ownSpotScreen: the one on which it was
  // chosen (corner), null: any. hasHomeSpot: a fixed place at the bottom in the middle, above the
  // taskbar, until the user drags it away
  hasHomeSpot = false;
const taskbarHeight = () =>
  // this high is the taskbar: if the figure lives right above it, its buttons stay above it too
  hasHomeSpot
    ? currentScreen.leiste === undefined
      ? 48
      : currentScreen.leiste / devicePixelRatio
    : 0;
const preferredSpot = () =>
  ownSpot
    ? [ownSpot[0] * innerWidth, ownSpot[1] * innerHeight]
    : hasHomeSpot
      ? [innerWidth / 2, innerHeight - taskbarHeight() - edgeMargin()]
      : null;
// Is it where the user wants it? Then it stays, whatever lies below. On another screen its place is
// only the first attempt.
const isChosenSpot = () =>
  ownSpot ? !ownSpotScreen || ownSpotScreen.join() === screenKey() : hasHomeSpot;
// With a home spot it only leaves to show, click or draw something and returns right after, even
// while it still thinks or speaks. Otherwise only when it is done.
const mayGoHome = () =>
    figureState === 'idle' ||
    (hasHomeSpot && ['listening', 'thinking', 'speaking'].includes(figureState)),
  isShowing = () => !!penGrip || penTip.classList.contains('an') || marks.size > 0,
  isStillShowing = () => isTeaching || isShowing();
// Here it rested last after seeing where text is (screen with size, place). If it learns nothing
// newer, that is the best place: any other one at the edge might lie on text again.
let lastRestSpot = null;
const screenLayout = () => [screenKey(), innerWidth, innerHeight].join(),
  rememberRestSpot = () => {
    lastRestSpot = { layout: screenLayout(), x: figureGoal.x, y: figureGoal.y };
  };
function goHome(instantly) {
  clearTimeout(homeTimer);
  if (flight) return flight.goHome(instantly);
  homeTimer = setTimeout(
    () => {
      if (!mayGoHome() || pointedMark) return; // in guided mode it stays next to its mark
      if (figureState !== 'idle' && isStillShowing()) return goHome();
      endCramped();
      if (isAway() || restMode) return flyTo();
      const margin = 112 * Math.max(1, figureScale),
        spots = []; // there is room for its buttons all around as well
      // it should not cover what was there a moment ago: then more places at the edge are
      // considered
      const avoidsText =
        !isChosenSpot() && performance.now() - (contentBelow ? contentBelow.since : 0) < 60000;
      for (const fx of [margin, innerWidth - margin])
        for (const fy of avoidsText
          ? [0.3, 0.55, 0.8, 0.2, 0.4, 0.5, 0.6, 0.7, 0.12, 0.88]
          : [0.3, 0.55, 0.8])
          spots.push([fx, innerHeight * fy]);
      // if it is there already, it also stays next to the mouse: then the user wants something from
      // it
      const cost = ([x, y]) => {
        const distance = Math.hypot(x - figureAt.x, y - figureAt.y);
        return (
          distance + (distance > 8 && Math.hypot(x - pointer.x, y - pointer.y) < 320 ? 5000 : 0)
        );
      };
      const knowsText = avoidsText && hasContentMap(),
        restSpotHere =
          !isChosenSpot() && lastRestSpot && lastRestSpot.layout === screenLayout()
            ? [lastRestSpot.x, lastRestSpot.y]
            : null;
      if (restSpotHere) spots.push(restSpotHere);
      spots.sort((a, b) => cost(a) - cost(b));
      const home =
        restSpotHere && !knowsText && cost(restSpotHere) < 5000 ? restSpotHere : preferredSpot();
      if (home) spots.unshift(home);
      flyTo(...findFreeSpot(spots, avoidsText));
      if (knowsText) rememberRestSpot();
    },
    instantly ? 0 : 3500,
  );
}
function clearText() {
  // Something else lies below the resting figure now (board_spot.py, figur_frei): if it covers text,
  // it goes to the next free place, first at the edge. Where the user put it, it stays.
  if (
    figureState !== 'idle' ||
    isAnimating ||
    movingFrom ||
    restMode ||
    isAway() ||
    pointedMark ||
    isAtSeat ||
    isShowing() ||
    isInUse() ||
    isChosenSpot() ||
    !hasContentMap()
  )
    return;
  const scale = drawnScale(),
    margin = 112 * Math.max(1, figureScale),
    blocking = obstacles(),
    areaAt = (x, y) => [x - 46 * scale, y - 40 * scale, 92 * scale, 84 * scale],
    costAt = (x, y) =>
      (textBelow(...areaAt(x, y)) + 6 * overlapArea(...areaAt(x, y), blocking)) /
      (92 * scale * 84 * scale),
    costNow = costAt(figureAt.x, figureAt.y);
  if (costNow < 0.06) return rememberRestSpot();
  const byDistance = (a, b) =>
      Math.hypot(a[0] - figureAt.x, a[1] - figureAt.y) -
      Math.hypot(b[0] - figureAt.x, b[1] - figureAt.y),
    isFarFromPointer = ([x, y]) => Math.hypot(x - pointer.x, y - pointer.y) > 200,
    edgeSpots = [],
    innerSpots = [];
  for (let y = margin; y <= innerHeight - margin; y += 40) {
    for (const x of [margin, innerWidth - margin]) edgeSpots.push([x, y]);
    for (let x = margin + 80; x < innerWidth - margin; x += 80) innerSpots.push([x, y]);
  }
  const all = [
      ...edgeSpots.filter(isFarFromPointer).sort(byDistance),
      ...innerSpots.filter(isFarFromPointer).sort(byDistance),
    ],
    free =
      all.find(spot => costAt(...spot) < 0.04) ||
      edgeSpots
        .filter(isFarFromPointer)
        .reduce(
          (best, other) => (costAt(...other) < costAt(...best) - 0.02 ? other : best),
          [figureAt.x, figureAt.y],
        );
  if (costAt(...free) < 0.7 * costNow) flyTo(...free);
  rememberRestSpot();
}
function splitText(text, maxLength = 120) {
  // Long texts like subtitles: sentence by sentence, at most about 120 characters each. One huge
  // bubble looks bad.
  const sentences = String(text).split(/(?<=[.!?]["»”)]*)\s+/),
    parts = []; // the full stop in "2.5 GB" or "a.txt" does not end a sentence
  for (const sentence of sentences.map(part => part.trim()).filter(Boolean)) {
    if (parts.length && (parts.at(-1) + ' ' + sentence).length <= maxLength)
      parts[parts.length - 1] += ' ' + sentence;
    else parts.push(sentence);
  }
  return parts;
}
function setWords(text) {
  const words = String(text).match(/\S+\s*/g) || [],
    interval = Math.min(34, 620 / Math.max(words.length, 1));
  bubble.replaceChildren(
    ...words.map((word, i) => {
      const span = document.createElement('span');
      span.textContent = word;
      span.style.animationDelay = Math.round(i * interval) + 'ms';
      return span;
    }),
  );
}
// What is written instead of spoken, because a video is running or it should be silent
// (dirigent/voice.py): larger, and as long as it takes to notice it next to the video and to read
// it. If the next sentence of the same answer arrives, the text goes on growing instead of starting
// again. If there is a card, it comes after that.
// With the mouse on it, it stays; if it appears where the mouse already is, it goes after its time:
// then the user may be working below it.
let readingText = null,
  pendingText = null; // which part is shown right now, and since when
// look at it, then read
const readingTime = (text, isFirst) => (isFirst ? 2200 : 700) + Math.max(2300, text.length * 65);
function showToRead(text, isRed) {
  if (card.classList.contains('da')) {
    pendingText = { text, isRed };
    return;
  }
  clearTimeout(bubbleTimer);
  const parts = splitText(text, 180),
    index = readingText ? readingText.index : 0,
    goesOn =
      !!readingText &&
      index < parts.length &&
      parts.slice(0, index).every((part, position) => part === readingText.parts[position]) &&
      parts[index].startsWith(readingText.parts[index]);
  readingText = goesOn ? { ...readingText, parts } : { parts, index: 0, since: performance.now() };
  const show = () => {
    const part = parts[readingText.index],
      wasOpen = bubble.classList.contains('da'),
      before = bubble.textContent.trim(),
      shownWords = wasOpen && before && part.startsWith(before) ? before.split(/\s+/).length : 0;
    if (!shownWords || part !== before || !bubble.classList.contains('lesen')) {
      bubble.classList.add('lesen');
      setWords(part);
      // what was there already simply stays
      [...bubble.children].forEach((word, position) => {
        if (position < shownWords) word.style.animation = 'none';
        else
          word.style.animationDelay =
            parseFloat(word.style.animationDelay) * (1 - shownWords / bubble.children.length) +
            'ms';
      });
    }
    bubble.classList.toggle('rot', !!isRed);
    bubble.classList.add('da');
    placeBeside(bubble, !wasOpen);
    const next = () => {
      if (isUserReading()) {
        bubbleTimer = setTimeout(next, 400);
        return;
      }
      if (readingText.index + 1 < parts.length) {
        readingText = { parts, index: readingText.index + 1, since: performance.now() };
        show();
      } else {
        readingText = null;
        bubble.classList.remove('da');
      }
    };
    bubbleTimer = setTimeout(
      next,
      Math.max(
        1800,
        readingTime(part, !readingText.index) - (performance.now() - readingText.since),
      ),
    );
  };
  show();
}
function say(text, isRed, stays) {
  // stays: it remains until something new arrives (guided mode: the user reads while searching).
  clearTimeout(bubbleTimer);
  readingText = null;
  if (text) {
    pendingText = null;
    bubble.classList.remove('lesen');
  }
  const parts = text && String(text).length > 140 ? splitText(text) : [text];
  const show = i => {
    const part = parts[i];
    const wasOpen = bubble.classList.contains('da'),
      isDifferent = bubble.textContent !== (part || '');
    if (isDifferent || !wasOpen) setWords(part || '');
    bubble.classList.toggle('rot', !!isRed);
    bubble.classList.toggle('da', !!part && !card.classList.contains('da'));
    if (bubble.classList.contains('da')) placeBeside(bubble, !wasOpen);
    if (!part) return;
    const duration =
      stays && i + 1 === parts.length
        ? 900000
        : isTeaching && i + 1 === parts.length
          ? 60000
          : parts.length > 1
            ? Math.max(2400, part.length * 60)
            : Math.max(3500, part.length * 85);
    // if the mouse is on it, the user is still reading: neither does the sentence go nor does the
    // next part arrive
    const next = () => {
      if (isUserReading()) bubbleTimer = setTimeout(next, 400);
      else if (i + 1 < parts.length) show(i + 1);
      else bubble.classList.remove('da');
    };
    bubbleTimer = setTimeout(next, duration);
  };
  show(0);
}
function emphasize(box, text, words) {
  // The hint on the card with highlighted key names. Here, too, text only goes in as text, never as
  // HTML.
  const keys = (Array.isArray(words) ? words : []).map(String).filter(Boolean);
  let rest = String(text || '');
  box.replaceChildren();
  while (rest) {
    const start = Math.min(...keys.map(key => rest.indexOf(key)).filter(index => index >= 0));
    if (!Number.isFinite(start)) {
      box.append(rest);
      break;
    }
    const key = keys.find(word => rest.startsWith(word, start)),
      bold = document.createElement('b');
    if (start) box.append(rest.slice(0, start));
    bold.textContent = key;
    box.append(bold);
    rest = rest.slice(start + key.length);
  }
}
function setState(state) {
  figureState = state;
  ignoredState = '';
  blob.state = state;
  if (state === 'listening') freshBoard = null;
  if (mayGoHome()) goHome();
  else clearTimeout(homeTimer);
  updateRest();
}

// Drawing: the figure holds the pen.
function jitter(seed) {
  let value = seed;
  return () => (value = (value * 16807) % 2147483647) / 2147483647 - 0.5;
}
function shapePath(form, seed) {
  const noise = jitter(seed * 7919 + 11),
    [x, y] = toPage(form.x ?? 0, form.y ?? 0),
    [x2, y2] = toPage(form.x2 ?? 0, form.y2 ?? 0);
  const left = Math.min(x, x2),
    top = Math.min(y, y2),
    width = Math.abs(x2 - x),
    height = Math.abs(y2 - y);
  if (form.form === 'kreis') {
    // As if by hand: a good full turn, slightly warped.
    const centerX = left + width / 2,
      centerY = top + height / 2,
      radiusX = width / 2 + 12,
      radiusY = height / 2 + 10,
      points = [];
    for (let i = 0; i <= 44; i++) {
      const angle = -2.2 + (i / 44) * 6.75,
        swell = 1 + (i / 44) * 0.05 + noise() * 0.008;
      points.push([
        centerX + Math.cos(angle) * radiusX * swell,
        centerY + Math.sin(angle) * radiusY * swell,
      ]);
    }
    return smoothOpen(points);
  }
  if (form.form === 'rahmen')
    return `M${left - 6},${top - 5}L${left + width + 7},${top - 6}L${left + width + 6},${top + height + 7}L${left - 7},${top + height + 5}L${left - 6},${top - 8}`;
  if (form.form === 'freihand') return smoothOpen(form.punkte.map(point => toPage(...point)));
  const bendX = (x + x2) / 2 - (y2 - y) * 0.08,
    bendY = (y + y2) / 2 + (x2 - x) * 0.08;
  if (form.form === 'pfeil') {
    const angle = Math.atan2(y2 - bendY, x2 - bendX),
      headSize = clamp(Math.hypot(x2 - x, y2 - y) * 0.22, 14, 26),
      barb = turn =>
        `${x2 - Math.cos(angle + turn) * headSize},${y2 - Math.sin(angle + turn) * headSize}`;
    return `M${x},${y}Q${bendX},${bendY} ${x2},${y2}L${barb(0.5)}L${x2},${y2}L${barb(-0.5)}`;
  }
  if (form.form === 'unterstrich')
    return smoothOpen(
      Array.from({ length: 9 }, (_, i) => [
        x + ((x2 - x) * i) / 8,
        y + ((y2 - y) * i) / 8 + 4 + noise() * 3,
      ]),
    );
  return `M${x},${y}L${x2},${y2}`;
}
function smoothClosed(points) {
  // A closed path that is smooth everywhere: start and end meet without a kink and without
  // overlapping.
  const middle = (a, b) => `${((a[0] + b[0]) / 2).toFixed(1)},${((a[1] + b[1]) / 2).toFixed(1)}`,
    count = points.length;
  let path = `M${middle(points[count - 1], points[0])}`;
  for (let i = 0; i < count; i++)
    path += `Q${points[i][0].toFixed(1)},${points[i][1].toFixed(1)} ${middle(points[i], points[(i + 1) % count])}`;
  return path + 'Z';
}
function smoothOpen(points) {
  let path = `M${points[0][0].toFixed(1)},${points[0][1].toFixed(1)}`;
  for (let i = 1; i < points.length - 1; i++)
    path += `Q${points[i][0].toFixed(1)},${points[i][1].toFixed(1)} ${((points[i][0] + points[i + 1][0]) / 2).toFixed(1)},${((points[i][1] + points[i + 1][1]) / 2).toFixed(1)}`;
  return path + `L${points.at(-1)[0].toFixed(1)},${points.at(-1)[1].toFixed(1)}`;
}
// Every drawing has a number (toolbox.py): so a single one can go or change while the rest stays,
// even what is only just being drawn.
const removedNumbers = new Set(),
  drawnElements = () =>
    [...drawings.children, ...document.querySelectorAll('.schild')].filter(
      element => !element.classList.contains('weg'),
    ),
  byNumber = numbers => drawnElements().filter(element => numbers.includes(element.dataset.nr));
function removeElements(elements) {
  for (const element of elements) {
    clearTimeout(fadeTimers.get(element));
    fadeTimers.delete(element);
    element.classList.add('weg');
    element.classList.remove('da');
  }
  setTimeout(() => elements.forEach(element => element.remove()), 300);
  if (elements.some(element => element.classList.contains('brett'))) layerBoards();
}
function removeByNumber(numbers) {
  for (const number of numbers) removedNumbers.add(number);
  const elements = byNumber(numbers);
  removeElements(elements);
  removeEmptyBoards(elements.map(element => element.board));
}
// A board without ink on it goes too.
function removeEmptyBoards(boards) {
  const drawn = drawnElements();
  removeElements(
    [...new Set(boards)].filter(
      board =>
        board &&
        !board.classList.contains('weg') &&
        !drawn.some(element => element.board === board),
    ),
  );
}
function keepVisible(element, ms) {
  // At least this much longer; never shorter, and what does not fade at all stays that way.
  if (!element || !fadeTimers.has(element)) return;
  if (element.visibleUntil < performance.now() + ms) {
    clearTimeout(fadeTimers.get(element));
    fadeLater(element, ms);
  }
  if (element.board) keepVisible(element.board, ms);
}
function boardUnder(form) {
  // On which board a drawing stands.
  const points =
      form.punkte && form.form === 'freihand'
        ? form.punkte
        : [
            [form.x, form.y],
            [form.x2 ?? form.x, form.y2 ?? form.y],
          ],
    middle = axis =>
      (Math.min(...points.map(point => point[axis])) +
        Math.max(...points.map(point => point[axis]))) /
      2,
    [x, y] = toPage(middle(0), middle(1)),
    board = listBoards().findLast(
      board => board.left <= x && x <= board.right && board.top <= y && y <= board.bottom,
    );
  return board && board.board;
}
// rushCount: a board is being moved, so what is just being drawn is finished at once. releaseBoard,
// onBoardSettled (bedienung.js): the mouse lets go of it, and its handles only return when it
// stands.
let rushCount = 0,
  releaseBoard = () => {},
  onBoardSettled = () => {},
  refreshBoardDrag = () => {};
async function moveBoard(message) {
  // The board message.nr comes into the box message.k, every drawing by its own move message.je
  // (board_changes.py). All in real pixels.
  const leaving = byNumber(message.geht || []);
  for (const element of leaving) element.classList.add('geht');
  // what is about to be replaced goes first: otherwise the rest would glide over it
  if (leaving.length && !reducedMotion) await wait(130);
  const toPageMove = move => [
      move[0],
      (move[0] * currentScreen.links + move[1] - currentScreen.links) / devicePixelRatio,
      (move[0] * currentScreen.oben + move[2] - currentScreen.oben) / devicePixelRatio,
    ],
    header = message.nr ? byNumber([message.nr])[0] : null,
    present = byNumber(Object.keys({ ...message.je, ...message.neu }));
  const board = header ? header.board : present.find(element => element.board)?.board;
  if (!board || board.classList.contains('weg')) return;
  const [left, top] = toPage(message.k[0], message.k[1]),
    [right, bottom] = toPage(message.k[2], message.k[3]),
    moves = new Map(
      present
        .filter(element => (message.je || {})[element.dataset.nr])
        .map(element => [element, toPageMove(message.je[element.dataset.nr])]),
    );
  if (header && message.titel) moves.set(header, toPageMove(message.titel));
  const loose = [...new Set(present.map(element => element.board))].filter(
    other => other && other !== board && !other.classList.contains('weg'),
  ); // single forms without a common board: each has its own
  const movesOn = board => new Map([...moves].filter(([element]) => element.board === board)),
    boxAfter = board => {
      const move = [...movesOn(board).values()][0] || ORIGINAL_PLACEMENT,
        edges = ['l', 'o', 'r', 'u'].map(
          (name, i) => move[0] * +board.dataset[name] + move[1 + (i % 2)],
        );
      return { left: edges[0], top: edges[1], right: edges[2], bottom: edges[3] };
    };
  // what is arranged differently by this (brett._neu_geordnet)
  const replaced = new Map(
    byNumber(Object.keys(message.neu || {})).map(element => [
      element,
      message.neu[element.dataset.nr],
    ]),
  );
  await Promise.all([
    glideBoard(
      board,
      loose.length ? boxAfter(board) : { left, top, right, bottom },
      movesOn(board),
      replaced,
    ),
    ...loose.map(other => glideBoard(other, boxAfter(other), movesOn(other))),
  ]);
}
async function drawForms(
  forms,
  keepMs,
  stays,
  startChapter,
  isLesson,
  wipesBefore = wipeCount,
  lessonWipesBefore = lessonWipeCount,
  instantly = false,
) {
  // wipesBefore, lessonWipesBefore: the state when the order came, not when the queue reaches it.
  // startChapter: the chapter when the order came. If a new order wipes before (chapter++), a
  // fleeting drawing stops; one that is meant to stay is finished at once, without the figure.
  // "wisch weg" stops it, otherwise it would come back after wiping.
  const created = [],
    screen = screenKey(),
    isWiped = () =>
      wipesBefore !== wipeCount || (isLesson && lessonWipesBefore !== lessonWipeCount),
    isOutdated = () => startChapter !== chapter || isWiped(),
    isInstant = () => instantly || movingFrom || rushCount || isOutdated(),
    isOver = () => isWiped() || (!instantly && isOutdated() && !stays);
  clearTimeout(homeTimer);
  const register = element => {
    element.dataset.schirm = screen;
    element.classList.toggle('fremd', screen !== screenKey());
    element.siblings = created;
    if (stays) element.classList.add('bleibt');
    if (isLesson) {
      element.classList.add('lektion');
      if (element.classList.contains('brett')) showStepDots(element);
    }
  };
  if (isOver()) return;
  forms = forms.filter(form => !removedNumbers.has(form.nr));
  const predecessors = new Map(
    forms
      .filter(form => form.ersetzt)
      .map(form => [form, byNumber([form.ersetzt])])
      .filter(([, elements]) => elements.length),
  );
  // if the changed part needs more space, its board grows instead of a second one appearing
  for (const [form, elements] of predecessors) {
    const onBoard = elements.find(element => element.board);
    if (onBoard && BOARD_FORMS[form.form] && form.form !== 'tafel')
      await growBoard(onBoard.board, formBox(form), isInstant);
  }
  for (const area of boardAreas(
    forms.filter(form => form.form !== 'tafel' || !predecessors.has(form)),
  )) {
    // Matrices and formulas lie on a matt plate, otherwise they cannot be read above a web page.
    const [plate, done] = addBoard(area, isInstant);
    register(plate);
    fadeLater(plate, keepMs);
    created.push(plate);
    if (!isLesson) freshBoard = plate;
    if (!reducedMotion && !isInstant()) await wait(230);
    else await done;
  }
  for (const [index, form] of forms.entries()) {
    if (isOver()) return;
    if (removedNumbers.has(form.nr)) continue; // removed singly in the meantime
    // What changed is swapped softly in its place without writing everything again: what stayed the
    // same does not move. Model and matrix product have their own way of building up.
    const old = predecessors.get(form) || [],
      isSwap = old.length > 0 && form.form !== 'modell' && form.form !== 'matrixprodukt';
    if (old.length && !isSwap) removeElements(old);
    if (form.form !== 'text') {
      const group = addSvg('g', { class: form.farbe ? 'f-' + form.farbe : '' }),
        isInstantHere = () => isSwap || isInstant() || group.classList.contains('weg'),
        before = old.findLast(element => element.parentNode === drawings);
      register(group);
      if (before) before.after(group);
      else drawings.append(group);
      fadeLater(group, keepMs);
      created.push(group);
      if (form.name) group.dataset.name = form.name;
      if (form.nr) group.dataset.nr = form.nr;
      if (form.form === 'tafel') group.classList.add('kopf');
      // the board stays as long as the last thing that comes onto it, and the sentence stands below
      // it
      if ((group.board = boardUnder(form))) {
        keepVisible(group.board, keepMs);
        if (!isTeaching) freshBoard = group.board;
      }
      if (isSwap) group.classList.add('kommt');
      if (BOARD_FORMS[form.form]) await drawForm(group, form, isInstantHere);
      // on the board swiftly from form to form
      else
        await drawStroke(
          group,
          shapePath(form, index + 1),
          isInstantHere,
          forms.some(other => BOARD_FORMS[other.form]) ? 260 : undefined,
        );
      // something entirely different: the old goes first, otherwise both would be read on top of
      // each other
      if (
        isSwap &&
        old.some(
          element =>
            element.form && element.form.form !== form.form && !element.classList.contains('geht'),
        ) &&
        !reducedMotion &&
        !isInstant()
      ) {
        removeElements(old.splice(0));
        await wait(130);
      }
      if (isSwap) {
        group.getBoundingClientRect();
        group.classList.remove('kommt');
      }
    }
    if (isSwap) {
      removeElements(old);
      if (!reducedMotion && !isInstant()) await wait(260);
    }
    if (isOver()) return;
    if (removedNumbers.has(form.nr)) continue;
    if (form.text && !BOARD_FORMS[form.form]) {
      const label = document.createElement('div');
      label.className = 'schild';
      label.textContent = form.text;
      register(label);
      if (form.nr) label.dataset.nr = form.nr;
      label.board = boardUnder(form);
      document.body.append(label);
      const [x, y] = toPage(form.x, form.y),
        [x2, y2] = form.x2 === undefined ? [x, y] : toPage(form.x2, form.y2);
      const above = Math.min(y, y2) - label.offsetHeight - 18,
        labelX = form.form === 'pfeil' ? x : Math.min(x, x2),
        labelY = form.form === 'pfeil' ? y + (y < y2 ? -40 : 12) : form.form === 'text' ? y : above;
      label.style.left = clamp(labelX, 8, innerWidth - label.offsetWidth - 8) + 'px';
      label.style.top =
        clamp(labelY < 8 ? Math.max(y, y2) + 18 : labelY, 8, innerHeight - label.offsetHeight - 8) +
        'px';
      label.classList.add('da');
      fadeLater(label, keepMs);
      created.push(label);
    }
  }
  movePen();
  layerBoards();
  if (forms.some(form => removedNumbers.has(form.nr)))
    removeEmptyBoards(created.filter(element => element.classList.contains('brett')));
  if (instantly && bubble.classList.contains('da')) placeBeside(bubble, true);
  if (instantly || !isInstant()) moveBesideDrawing(created);
  if (mayGoHome()) goHome();
}
let wipeCount = 0,
  lessonWipeCount = 0;
function wipe(only) {
  if (!only || only === 'alle') wipeCount++;
  else if (only === 'lektion') lessonWipeCount++;
  // only: "alle" (everything but the user's circles, for example when the board moves), "dirigent"
  // (the fleeting drawings; what is meant to stay stays), "nutzer" (the user's circles) or empty
  // (everything).
  if (only !== 'nutzer') {
    chapter++;
    drawingQueue = Promise.resolve();
    movePen();
  }
  // marks otherwise only go when sticky_marks.py says so: one should be able to glide to the next
  // place
  if (!only) removeMarks();
  const elements = [...drawings.children, ...document.querySelectorAll('.schild, .brett')]
    .filter(element => !element.classList.contains('zeiger'))
    .filter(
      element =>
        !only ||
        (only === 'alle' && !element.classList.contains('nutzer')) ||
        (only === 'lektion' && element.classList.contains('lektion')) ||
        (only !== 'lektion' &&
          only !== 'alle' &&
          (only === 'nutzer') === element.classList.contains('nutzer') &&
          !(only === 'dirigent' && element.classList.contains('bleibt'))),
    );
  removeElements(elements);
}

// Circling: the user draws with the mouse while the talk key is held.
// The area only shows that it counts. The mouse is read by the main program (windows.Mausweg); the
// stage itself never takes a click.
const drawArea = $('flaeche'),
  USER_STROKE_MS = 30000;
let userStroke = null;
function setDrawMode(isOn) {
  drawArea.classList.toggle('an', !!isOn);
  if (!isOn && userStroke) endStroke();
}
function strokePath(points) {
  return smoothOpen(
    points.length > 1 ? points : [points[0], [points[0][0] + 0.5, points[0][1] + 0.5]],
  );
}
// A stroke belongs to its place on the screen (group.points, in real pixels), wherever the stage goes
// meanwhile: on another screen it cannot be seen, and back here it lies where it was.
function placeStroke(group) {
  if (!group.points.length) return;
  const { links, oben, breite, hoehe } = currentScreen,
    [x, y] = group.points.at(-1),
    path = strokePath(group.points.map(point => toPage(...point)));
  group.classList.toggle(
    'fremd',
    x < links || x >= links + breite || y < oben || y >= oben + hoehe,
  );
  for (const line of group.children) line.setAttribute('d', path);
}
function fadeStroke() {
  const group = userStroke;
  userStroke = null;
  setTimeout(() => {
    group.classList.add('weg');
    setTimeout(() => group.remove(), 300);
  }, USER_STROKE_MS);
}
function endStroke() {
  const points = userStroke.points
    .slice(0, 2000)
    .map(point => toPage(...point).map(value => Math.round(value)));
  fadeStroke();
  // stage.py passes this on to the main program
  console.log('UMKREIS:' + JSON.stringify({ punkte: points, dpr: devicePixelRatio }));
}
// The main program reads the way of the mouse itself (mouse hook) and sends the points in real
// pixels.
function onUserStroke(message) {
  if (!userStroke) {
    userStroke = document.createElementNS(NS, 'g');
    userStroke.setAttribute('class', 'nutzer');
    for (const className of ['k', 'r']) {
      const path = document.createElementNS(NS, 'path');
      path.setAttribute('class', className);
      userStroke.append(path);
    }
    drawings.append(userStroke);
  }
  userStroke.points = message.punkte || [];
  placeStroke(userStroke);
  if (message.fertig) fadeStroke();
}

// A frame around the window it is acting in (real pixels; only on the screen of the stage).
const workBox = $('arbeit');
let workArea = null;
function setWork(message) {
  workArea = message && message.an ? message : null;
  // in the user's language
  if (message && typeof message.schild === 'string' && message.schild)
    $('arbeitsschild').textContent = message.schild;
  showWork();
}
function showWork() {
  const area = workArea;
  if (!area) {
    workBox.classList.remove('an');
    return;
  }
  const [left, top] = toPage(area.links, area.oben),
    [right, bottom] = toPage(area.rechts, area.unten);
  // Only the part on this screen; no frame if the window is entirely on the other one.
  const visibleLeft = Math.max(left, 0),
    visibleTop = Math.max(top, 0),
    visibleRight = Math.min(right, innerWidth),
    visibleBottom = Math.min(bottom, innerHeight);
  if (visibleRight - visibleLeft < 24 || visibleBottom - visibleTop < 24) {
    workBox.classList.remove('an');
    return;
  }
  Object.assign(workBox.style, {
    left: visibleLeft + 'px',
    top: visibleTop + 'px',
    width: visibleRight - visibleLeft + 'px',
    height: visibleBottom - visibleTop + 'px',
  });
  // at the upper edge: the label inside instead of above
  workBox.classList.toggle('innen', visibleTop < 30);
  workBox.classList.add('an');
}

// Status chips: for every helper of the swarm the name and what it is doing.
const chipsBox = $('chips'),
  CHIP_STATES = ['startet', 'arbeitet', 'wartet', 'fertig', 'fehler', 'gestoppt'];
let chipsTimer = 0;
function fitPrompt() {
  // If the subtitle wraps, the box is as wide as its longest line.
  const box = $('prompt'),
    range = document.createRange();
  box.style.width = '';
  if (!box.textContent) return;
  range.selectNodeContents(box);
  const lines = [...range.getClientRects()];
  if (lines.length > 1)
    box.style.width =
      Math.ceil(
        Math.max(...lines.map(line => line.right)) - Math.min(...lines.map(line => line.left)),
      ) +
      1 +
      'px';
}
function showChips(list) {
  clearTimeout(chipsTimer);
  list = Array.isArray(list) ? list.slice(0, 8) : [];
  chipsBox.replaceChildren(
    ...list.map(helper => {
      const chip = document.createElement('div'),
        dot = document.createElement('i'),
        name = document.createElement('b'),
        text = document.createElement('span');
      chip.className =
        'chip ' + (CHIP_STATES.includes(helper && helper.zustand) ? helper.zustand : 'arbeitet');
      name.textContent = String((helper && helper.name) || '');
      text.textContent = String((helper && helper.text) || '');
      chip.append(dot, name, text);
      return chip;
    }),
  );
  chipsBox.style.setProperty(
    '--spalten',
    list.length <= 4 ? list.length || 1 : Math.ceil(list.length / 2),
  );
  chipsBox.classList.toggle('da', list.length > 0);
  // When all are done, stopped or failed, the chips disappear by themselves (even if the main
  // program says nothing more).
  if (
    list.length &&
    list.every(helper => ['fertig', 'fehler', 'gestoppt'].includes(helper && helper.zustand))
  )
    chipsTimer = setTimeout(() => chipsBox.classList.remove('da'), 12000);
  placeAll();
}

// Stopwatch for a video: from the end of the sentence to the first action. The stopped number comes
// from the main program (the same as bis_aktion_s in the log); only the display in between runs
// here.
let promptTimer = 0;
const stopwatchBox = $('stoppuhr'),
  stopwatchValue = $('uz'),
  stopwatchList = $('ul'),
  stopwatchMedian = $('um');
let stopwatchStart = 0,
  isStopwatchRunning = false;
const formatSeconds = seconds => Number(seconds).toFixed(2) + ' s';
// emergency brake: if no stop ever comes, it stands still after that (otherwise the main program
// resets it)
const MAX_STOPWATCH_S = 120;
function stopwatchFrame() {
  if (!isStopwatchRunning) return;
  const seconds = (performance.now() - stopwatchStart) / 1000;
  if (seconds > MAX_STOPWATCH_S) {
    isStopwatchRunning = false;
    stopwatchBox.classList.remove('laeuft');
    stopwatchBox.classList.add('bereit');
    stopwatchValue.textContent = formatSeconds(0);
    return;
  }
  stopwatchValue.textContent = formatSeconds(seconds);
  requestAnimationFrame(stopwatchFrame);
}
function setStopwatch(message) {
  if (!message.an) {
    isStopwatchRunning = false;
    stopwatchBox.classList.remove('da');
    return;
  }
  const state = ['laeuft', 'halt', 'bereit'].includes(message.zustand) ? message.zustand : 'bereit';
  stopwatchBox.classList.remove('laeuft', 'halt', 'bereit');
  stopwatchBox.classList.add('da', state);
  if (state === 'laeuft') {
    stopwatchStart = performance.now() - Math.max(Number(message.seit_ms) || 0, 0);
    if (!isStopwatchRunning) {
      isStopwatchRunning = true;
      requestAnimationFrame(stopwatchFrame);
    }
  } else {
    isStopwatchRunning = false;
    stopwatchValue.textContent =
      state === 'halt' && Number.isFinite(Number(message.wert))
        ? formatSeconds(message.wert)
        : formatSeconds(0);
  }
  const list = Array.isArray(message.liste) ? message.liste.slice(-8) : [];
  stopwatchList.replaceChildren(
    ...list.map(entry => {
      const item = document.createElement('li'),
        label = document.createElement('span'),
        value = document.createElement('b');
      label.textContent = String((entry && entry.text) || '');
      value.textContent = formatSeconds((entry && entry.s) || 0);
      if (entry && entry.fertig === false) item.className = 'nein';
      item.append(label, value);
      return item;
    }),
  );
  // language: from the main program
  if (typeof message.titel === 'string' && message.titel)
    stopwatchBox.querySelector('.t').textContent = message.titel;
  // The text in the user's language comes from the main program.
  stopwatchMedian.textContent =
    message.median == null
      ? ''
      : typeof message.median_text === 'string'
        ? message.median_text
        : `Median ${formatSeconds(message.median)} (${message.anzahl})`;
}

// A picture of the drawings (tool ausschnitt, dirigent/stage_picture.py): the window hands it over
// itself. On the screen nothing changes, except that what lies over the wanted part and is no
// drawing (figure, bubble, card, notes) steps aside for these few milliseconds.
// nrn: exactly these drawings, with a little room around them; otherwise kasten: this part of the
// stage. The answer says where it lies, both in real pixels from the corner of the stage.
const answer = message => console.log('ANTWORT:' + JSON.stringify(message)),
  PICTURE_PADDING = 12;
function boxOfDrawings(numbers) {
  const chosen = isAsleep ? [] : byNumber(numbers),
    // if nothing else is on the board, it comes along as a whole
    isWholeBoard = board =>
      drawnElements().every(
        element => element.board !== board || numbers.includes(element.dataset.nr),
      ),
    boxes = [
      ...new Set(
        chosen.map(element =>
          element.board && isWholeBoard(element.board) ? element.board : element,
        ),
      ),
    ]
      .map(element => element.getBoundingClientRect())
      .filter(box => box.width > 0 && box.height > 0);
  return (
    boxes.length && [
      Math.min(...boxes.map(box => box.left)) - PICTURE_PADDING,
      Math.min(...boxes.map(box => box.top)) - PICTURE_PADDING,
      Math.max(...boxes.map(box => box.right)) + PICTURE_PADDING,
      Math.max(...boxes.map(box => box.bottom)) + PICTURE_PADDING,
    ]
  );
}
function poseForPicture(message) {
  const result = { art: 'foto', nr: message.nr, ok: true },
    dpr = devicePixelRatio,
    wanted = message.nrn ? boxOfDrawings(message.nrn) : message.kasten.map(value => value / dpr);
  const [left, top, right, bottom] = (wanted || [0, 0, 0, 0]).map((value, i) =>
    clamp(value, 0, i % 2 ? innerHeight : innerWidth),
  );
  if (right <= left || bottom <= top) return answer({ ...result, ok: false, grund: 'nichts da' });
  const isInTheWay = element => {
    const box = element.getBoundingClientRect();
    return box.left < right && box.right > left && box.top < bottom && box.bottom > top;
  };
  // some only hold others and have no size of their own; the line around the screen covers nothing
  for (const element of document.body.children)
    if (
      !element.matches('#tafel,.brett,.schild,#rand') &&
      [element, ...element.querySelectorAll('*')].some(isInTheWay)
    )
      element.classList.add('beiseite');
  result.kasten = [left, top, right, bottom].map(value => Math.round(value * dpr));
  result.farbe = getComputedStyle(document.documentElement).getPropertyValue('--grund').trim();
  nextPaint().then(() => answer(result)); // only when it is painted
}
// The picture is taken. Everything is there again at once: fading in, it would look as if it had
// been loaded anew.
function endPose() {
  for (const element of document.querySelectorAll('.beiseite')) {
    element.classList.add('starr');
    element.classList.remove('beiseite');
    // asking for the style applies it now; waiting for a frame is not enough on a busy PC
    void getComputedStyle(element).opacity;
    element.classList.remove('starr');
  }
}

// A broken form does not hold up the next ones. And if nothing is waiting after that, the pen is
// gone: if drawing broke off in the middle, the figure would hang there with its tip until somebody
// wiped.
const enqueue = step => {
  const queued = (drawingQueue = drawingQueue
    .then(step)
    .catch(error => console.warn('Zeichnung', error))
    .then(() => {
      if (drawingQueue !== queued || !(penGrip || penTip.classList.contains('an'))) return;
      movePen();
      if (mayGoHome()) goHome();
    }));
};
let lastScreenLayout = ''; // screen and size at the last "schirm"
// If it listens freely (dirigent/free_talk.py), a small dot on it shows that it may be meant (ring)
// or surely is (voll). An element of its own, independent of the look of the figure, without
// movement.
const attentionDot = figure.appendChild(document.createElement('i'));
attentionDot.id = 'merkt';
attentionDot.setAttribute('aria-hidden', 'true');
let attentionTimer = 0;
function showAttention(message) {
  clearTimeout(attentionTimer);
  attentionDot.className = ['ring', 'voll'].includes(message.wie) ? message.wie : '';
  if (attentionDot.className)
    attentionTimer = setTimeout(
      () => {
        attentionDot.className = '';
      },
      clamp(+message.s || 4, 1, 10) * 1000,
    );
}
const handlers = {
  umzug: startMove,
  passt: reportFit,
  // painted here: now the window may be seen (stage.py verhuelle)
  sichtbar: message => {
    nextPaint().then(() => answer({ art: 'sichtbar', nr: message.nr, ok: true }));
  },
  schirm: message => {
    const margin = edgeMargin(),
      layout = [message.links, message.oben, innerWidth, innerHeight].join();
    if (isInTransit()) {
      if (!movingFrom && layout === lastScreenLayout) return;
      if (restMode !== 'weg') hideout.detach();
    }
    lastScreenLayout = layout;
    document.documentElement.classList.remove('ohneort');
    currentScreen = message;
    showOnlyHere();
    arrive();
    updatePointer();
    rebuildMarks();
    showWork();
    figureAt.x = clamp(figureAt.x, margin, innerWidth - margin);
    figureAt.y = clamp(figureAt.y, margin, innerHeight - margin);
    if (restMode) {
      chooseEdge(restMode);
      const [x, y] = restSpot();
      Object.assign(figureAt, { x, y, vx: 0, vy: 0 });
      if (restMode === 'weg') onGone();
    }
    if (flight) {
      if (restMode !== 'weg' && !isDragged()) flight.appearAtHome();
      return updateRest();
    }
    flyTo(figureAt.x, figureAt.y);
    if (figureState === 'idle') goHome(true);
  },
  // where the taskbar begins, and whether something fills the whole screen in front
  leiste: message => {
    const floorBefore = floorY();
    taskbars.set(`${message.links},${message.oben}`, message);
    if (!flight) return;
    if (floorY() !== floorBefore && restMode !== 'weg') flight.goHome();
    updateRest();
  },
  // The main program determines the state (dirigent/figure.py) and sends every change; nothing is
  // reset here.
  zustand: message => {
    setState(message.zustand);
    if (message.wort !== undefined)
      say(message.wort, message.zustand === 'error' || message.zustand === 'stopped');
  },
  pegel: message => {
    activeBody.level = message.wert;
  },
  flieg: message =>
    enqueue(() => {
      goNextTo(...toPage(message.x, message.y), !!message.text);
      if (message.text) say(message.text);
      if (mayGoHome()) goHome();
    }),
  sage: message =>
    message.lesen
      ? showToRead(String(message.text || ''), message.rot)
      : say(message.text, message.rot, message.haelt),
  zeichne: message => {
    const chapterNow = chapter,
      wipes = wipeCount,
      lessonWipes = lessonWipeCount;
    enqueue(() =>
      drawForms(
        message.formen,
        message.dauer_ms,
        !!message.bleibt,
        chapterNow,
        !!message.lektion,
        wipes,
        lessonWipes,
        !!message.sofort,
      ),
    );
  },
  // emergency stop: what is already on its way is finished at once
  anhalten: () => {
    chapter++;
    movePen();
  },
  // what is below the stage: nothing moves because of it, unless the look was made for exactly that
  // (frei)
  inhalt: message => {
    contentBelow =
      message.spalten > 0 && typeof message.voll === 'string'
        ? { ...message, since: performance.now() }
        : null;
    if (message.frei) clearText();
  },
  unterricht: message => {
    lessonStep = { number: 0, total: 0 };
    setFocus(false);
    setTeaching(message.an);
  },
  schritt: message => {
    lessonStep = { number: +message.n || 0, total: Math.min(+message.von || 0, 12) };
    enqueue(() => {
      showStepDots();
      setFocus(!!message.fokus);
    });
  },
  hebe: message => {
    const startChapter = chapter;
    enqueue(() => pointOut(message.ziele, startChapter));
  },
  // turn the model on the board, cut it open, take it apart
  raum: message =>
    enqueue(async () => {
      const models = [...drawings.children].filter(
          element => element.model && !element.classList.contains('weg'),
        ),
        group = models.findLast(element => !element.classList.contains('fremd')) || models.at(-1);
      if (!group) return;
      if (message.dauer_ms)
        for (const element of group.classList.contains('lektion')
          ? document.querySelectorAll('.lektion')
          : group.siblings)
          if (fadeTimers.has(element)) {
            clearTimeout(fadeTimers.get(element));
            fadeLater(element, message.dauer_ms);
          }
      if (message.drehe) await group.model.turnAround(message.tempo);
      else if (message.zoom) group.model.zoom(message.zoom);
      else if (message.aendern) {
        await group.model.change(message.aendern);
        if (message.hervor) group.model.highlight(message.hervor);
      }
    }),
  // nrn: only these, everything else stays and is finished
  wischen: message =>
    message && Array.isArray(message.nrn)
      ? removeByNumber(message.nrn)
      : wipe(message && message.nur),
  // the standing board glides to another place or size, with everything on it
  verlege: message => {
    releaseBoard();
    if (message.eile) rushCount++;
    enqueue(async () => {
      if (message.eile) rushCount--;
      await moveBoard(message);
    });
  },
  ziehprobe: message => dragTrial(message),
  // how a board arranges itself in every size (board_arrangement.py): arrives as soon as the mouse is on
  // it
  einteilung: message => {
    setLayout(message);
    refreshBoardDrag();
  },
  // work goes on at the board: it fades as a whole
  halte: message => {
    for (const element of byNumber(Object.keys(message.zeiten || {})))
      keepVisible(element, message.zeiten[element.dataset.nr]);
  },
  zettel: message => showNotes(message),
  // another colour and circling sparks: work without a limit
  persistent: message => {
    figure.classList.toggle('persistent', !!message.an);
    const label = $('anlauf');
    label.textContent = message.text || '';
    label.classList.toggle('da', !!message.an && !!message.text);
  },
  merkt: message => showAttention(message),
  // connected to a Claude chat, or one is listening
  chat: message => {
    const sign = $('chatzeichen');
    sign.classList.toggle('da', !!message.an);
    if (message.an) sign.textContent = message.text || '';
  },
  // while the user is demonstrating something: large and impossible to overlook
  aufnahme: message => {
    const label = $('aufnahme');
    label.classList.toggle('da', !!message.an);
    if (message.an) label.textContent = message.text || '';
  },
  // everything to be drawn up to here is there, including a 3D model without a graphics card in
  // fine quality (modell.js)
  fertig: message =>
    enqueue(async () => {
      await Promise.all(pendingWork);
      answer({ art: 'fertig', nr: message.nr, ok: true });
    }),
  foto: message => (message.fertig ? endPose() : poseForPicture(message)),
  umkreisen: message => setDrawMode(message.an),
  nutzer_strich: onUserStroke,
  karte: message => {
    ignoresCard = isOnlyForCard;
    $('ka').textContent = message.aktion;
    $('kz').textContent = message.ziel;
    $('ki').textContent = message.inhalt;
    $('ki').classList.toggle('fest', !!message.fest);
    emphasize($('kh'), message.hinweis, message.tasten);
    const countdown = $('kb');
    countdown.style.transition = 'none';
    countdown.style.transform = 'scaleX(0)';
    if (message.sekunden) {
      countdown.style.transform = 'scaleX(1)';
      countdown.offsetWidth;
      countdown.style.transition = `transform ${message.sekunden}s linear`;
      countdown.style.transform = 'scaleX(0)';
    }
    const wasOpen = card.classList.contains('da');
    bubble.classList.remove('da');
    card.classList.add('da');
    setState('confirm');
    setSign(message.sekunden ? '' : 'frage'); // a countdown needs no yes
    if (flight) flight.goHome(true);
    placeBeside(card, !wasOpen);
    // only when the text is fitted (figuren.js): before that it is as wide as the last one
    if (!flight)
      queueMicrotask(() => {
        if (card.classList.contains('da') && !flight) flyTo(...cardSpot());
      });
  },
  // the main program sends the state after that
  karte_weg: () => {
    card.classList.remove('da');
    noteBoard.classList.remove('unter');
    setSign('');
    if (flight) flight.goHome();
    if (pendingText) {
      const pending = pendingText;
      pendingText = null;
      showToRead(pending.text, pending.isRed);
    }
  },
  // if the mouse comes to the figure, it stays: then the user wants something from it
  // (bedienung.js)
  maus: message => {
    rawPointer = [message.x, message.y];
    updatePointer();
  },
  chips: message => showChips(message.chips),
  arbeit: setWork,
  stoppuhr: setStopwatch,
  prompt: message => {
    // Subtitle in the video: what the user said, at the bottom in the middle; only the final full
    // stop is dropped, ? and ! stay.
    clearTimeout(promptTimer);
    const text = String(message.text || '').trim(),
      box = $('prompt');
    box.textContent = text ? `“${text.replace(/\.+$/, '')}”` : '';
    box.classList.toggle('da', !!text);
    fitPrompt();
    if (text)
      promptTimer = setTimeout(() => box.classList.remove('da'), Math.max(5000, text.length * 90));
  },
  // Mode "always listening": a narrow magenta border while it listens, fainter while it speaks
  // itself (then only "Stopp" counts).
  rand: message => {
    const border = $('rand');
    border.classList.toggle('an', !!message.an);
    border.classList.toggle('leise', !!message.leise);
  },
  abseits: message => {
    // {an, wie: 'weg' or 'klein', kanten: per screen ("left,top") where the mouse stops
    // (weggehen.aussen)}: at once, even if it was still listening to the sentence about it.
    isSentAway = !!message.an;
    if (!isSentAway) {
      if (restMode && !wantedRest()) comeOut();
      updateRest();
      return goHome(true);
    }
    awayMode = message.wie === 'weg' ? 'weg' : 'klein';
    stopEdges = Array.isArray(message.kanten)
      ? { [screenKey()]: message.kanten }
      : message.kanten || {};
    ignoredState = figureState;
    ignoresCard = card.classList.contains('da');
    clearTimeout(restTimer);
    bubble.classList.remove('da');
    retreat(wantedRest());
  },
  // karte: in this window there is only the card (card_window.py), the figure stands elsewhere
  leihe: message => {
    isLending = !!message.an;
    isOnlyForCard = !!message.karte;
    updateLending();
  },
  schlaf: message => {
    isAsleep = message.an;
    document.body.style.visibility = message.an ? 'hidden' : 'visible';
  },
};
// It is not there, but its signs come: the stage is only lent to this screen, or a reflex needs it
// completely (reflexe.js).
let isLending = false,
  isOnlyForCard = false,
  reflexTakesOver = false;
function updateLending() {
  // Without a way: the stage is moving in this very moment. When it comes back, the figure stands
  // or hides exactly where it was before.
  const isLentNow = isLending || reflexTakesOver;
  if (isLent === isLentNow) return;
  ignoredState = figureState;
  clearTimeout(restTimer);
  clearTimeout(homeTimer);
  releasePen();
  const layoutNow = () => [screenKey(), innerWidth, innerHeight].join();
  if (isLentNow) {
    beforeLending = {
      layout: layoutNow(),
      wanted: wantedRest(),
      restMode,
      hideSpot,
      x: figureGoal.x,
      y: figureGoal.y,
    };
    isLent = true;
    restMode = 'weg';
    chooseEdge('weg');
    bubble.classList.remove('da');
    return onGone();
  }
  const before = beforeLending;
  isLent = false;
  beforeLending = null;
  if (before && before.layout === layoutNow() && before.wanted === wantedRest()) {
    restoreSpot(before);
    return updateRest();
  }
  const wanted = wantedRest();
  if (!wanted) {
    if (restMode) comeOut();
    return updateRest();
  }
  bubble.classList.remove('da');
  retreat(wanted); // it was called in the meantime, or this is another screen
}
let reflexGrip = () => null,
  onReflexFinger = () => {},
  onReflexPointer = () => {},
  // Card and line of a reflex at the mouse (reflexe.js): where they are grabbed, what the finger
  // does, where the mouse is; and they make room for the approval card
  moveReflexAside = () => {};
// Notes: they stay until the user no longer wants them. They always arrive as a whole; only what
// changes is moved.
const noteBoard = document.createElement('div');
noteBoard.id = 'zettel';
document.body.append(noteBoard);
function showNotes(message) {
  const notes = Array.isArray(message.zettel) ? message.zettel : [],
    shownCards = () =>
      [...noteBoard.children].filter(noteCard => !noteCard.classList.contains('weg'));
  noteBoard.classList.toggle('aus', !message.an);
  noteBoard.classList.toggle(
    'voll',
    notes.reduce((lines, note) => lines + note.eintraege.length + 2, 0) > 22,
  );
  for (const noteCard of shownCards())
    if (!notes.some(note => note.name === noteCard.dataset.name)) {
      noteCard.classList.add('weg');
      setTimeout(() => {
        noteCard.remove();
        placeNotes();
      }, 280);
    }
  for (const note of notes) {
    let noteCard = shownCards().find(element => element.dataset.name === note.name);
    const isNew = !noteCard;
    if (isNew) {
      noteCard = document.createElement('div');
      noteCard.className = 'zettelkarte';
      noteCard.dataset.name = note.name;
      const header = document.createElement('div'),
        list = document.createElement('ol');
      header.className = 'kopf';
      header.append(document.createElement('b'), document.createElement('span'));
      noteCard.append(header, list);
      noteBoard.append(noteCard);
    }
    const [title, count] = noteCard.firstChild.children,
      list = noteCard.lastChild,
      done = note.eintraege.filter(entry => entry.ok).length,
      existing = new Map([...list.children].map(item => [item.dataset.schluessel, item])),
      occurrences = new Map();
    title.textContent = note.titel;
    count.textContent =
      note.art === 'haken' && note.eintraege.length ? `${done}/${note.eintraege.length}` : '';
    list.className = note.art;
    list.replaceChildren(
      ...note.eintraege.map((entry, i) => {
        const occurrence = (occurrences.get(entry.text) || 0) + 1,
          key = `${occurrence}:${entry.text}`;
        occurrences.set(entry.text, occurrence);
        let item = existing.get(key);
        if (!item) {
          item = document.createElement('li');
          item.dataset.schluessel = key;
          const dot = document.createElement('i'),
            label = document.createElement('span');
          label.textContent = entry.text;
          item.append(dot, label);
          if (!reducedMotion)
            label.animate(
              [{ clipPath: 'inset(-20% 100% -20% 0)' }, { clipPath: 'inset(-20% -5% -20% 0)' }],
              {
                duration: Math.min(220 + entry.text.length * 9, 700),
                delay: isNew ? 160 + i * 70 : 0,
                fill: 'backwards',
                easing: 'cubic-bezier(.4,0,.3,1)',
              },
            );
        }
        item.classList.toggle('ok', !!entry.ok);
        item.classList.toggle('dran', !!entry.dran);
        item.firstChild.textContent = note.art === 'zahlen' ? String(i + 1) : '';
        return item;
      }),
    );
  }
  notesFreshUntil = performance.now() + 2500;
  noteBoard.classList.remove('durch');
  placeNotes();
  leaveNotes();
}
function leaveNotes() {
  // It never sits on the notes.
  const scale = drawnScale();
  if (
    !noteBoard.classList.contains('aus') &&
    figureState === 'idle' &&
    overlapArea(
      figureAt.x - 46 * scale,
      figureAt.y - 40 * scale,
      92 * scale,
      84 * scale,
      [...noteBoard.querySelectorAll('.zettelkarte:not(.weg)')].map(noteCard =>
        noteCard.getBoundingClientRect(),
      ),
    ) > 0
  )
    goHome(true);
}
// If not everything fits on the screen: first smaller, then folding away what is done (the number
// at the top goes on counting it), and if even that is not enough, the notes end with a whole entry
// and say how many follow.
function condenseNotes() {
  // not scrollHeight: while a list glides in, that counts its place in this image and not where it
  // will stand
  const contentHeight = () => {
    const last = noteBoard.lastElementChild,
      moreLine = getComputedStyle(noteBoard, '::after');
    return (
      last.offsetTop +
      last.offsetHeight +
      (parseFloat(moreLine.height) + parseFloat(moreLine.paddingBottom) || 0)
    );
  };
  const isTooTall = () => contentHeight() > noteBoard.clientHeight + 2;
  noteBoard.classList.remove('eng', 'kurz', 'zu');
  for (const entry of noteBoard.querySelectorAll('.spaeter')) entry.classList.remove('spaeter');
  for (const level of ['eng', 'kurz', 'zu']) if (isTooTall()) noteBoard.classList.add(level);
  if (!noteBoard.classList.contains('zu')) return;
  const entries = [...noteBoard.querySelectorAll('.zettelkarte:not(.weg) li:not(.dran)')].filter(
    entry => entry.offsetHeight,
  );
  let hidden = 0;
  noteBoard.dataset.mehr = '…';
  while (isTooTall() && entries.length) {
    entries.pop().classList.add('spaeter');
    noteBoard.dataset.mehr = `… +${++hidden}`;
  }
}
// The notes never stand on the board: if it comes to their side, they go to the other one. If there
// is one as well, they end above it. They do not go back by themselves, that would only be unrest.
function placeNotes() {
  const isEmpty = noteBoard.classList.contains('aus') || !noteBoard.children.length;
  noteBoard.style.maxHeight = '';
  const helperOffset =
    chipsBox.classList.contains('da') &&
    (innerWidth + chipsBox.offsetWidth) / 2 + 12 > innerWidth - 16 - noteBoard.offsetWidth
      ? chipsBox.offsetHeight + 12
      : // on a narrow screen the card of the helpers reaches as far as the notes: then they hang
        // below it
        0;
  noteBoard.style.top = helperOffset ? 16 + helperOffset + 'px' : '';
  if (helperOffset) noteBoard.style.maxHeight = innerHeight - 16 - helperOffset - 64 + 'px';
  if (isEmpty) return noteBoard.classList.remove('links');
  condenseNotes();
  const width = noteBoard.offsetWidth,
    height = noteBoard.offsetHeight,
    boards = listBoards().map(board => ({
      left: board.left - 10,
      right: board.right + 10,
      top: board.top - 10,
      bottom: board.bottom + 10,
    }));
  const leftAt = onLeft => (onLeft ? 16 : innerWidth - 16 - width),
    cost = onLeft => overlapArea(leftAt(onLeft), 16, width, height, boards);
  let isLeft = noteBoard.classList.contains('links');
  if (cost(!isLeft) < cost(isLeft) * 0.5) {
    isLeft = !isLeft;
    noteBoard.classList.toggle('links', isLeft);
    if (!reducedMotion)
      noteBoard.animate(
        [
          { opacity: 0, transform: `translateX(${isLeft ? -20 : 20}px)` },
          { opacity: 1, transform: 'none' },
        ],
        { duration: 260, easing: 'cubic-bezier(.2,.8,.2,1)' },
      );
  }
  const limit = Math.min(
    ...boards
      .filter(board => board.left < leftAt(isLeft) + width && board.right > leftAt(isLeft))
      .map(board => board.top),
  );
  if (limit < 16 + helperOffset + height && limit - helperOffset >= 140) {
    noteBoard.style.maxHeight = limit - 16 - helperOffset + 'px';
    condenseNotes();
  }
}
new MutationObserver(records => {
  if (records.some(record => [...record.addedNodes].some(node => node.className === 'brett')))
    placeNotes();
}).observe(document.body, { childList: true });
// a board grows
new MutationObserver(placeNotes).observe(document.body, {
  subtree: true,
  attributes: true,
  attributeFilter: ['data-u'],
});
new MutationObserver(() => {
  placeNotes();
  setTimeout(leaveNotes, 300);
}).observe(chipsBox, { childList: true, attributes: true, attributeFilter: ['class'] });
// If the mouse goes below them, the user's or the figure's, the notes step back: what lies there is
// needed right now. What has just changed can be seen fully for a moment.
let notesFreshUntil = 0,
  notesTimer = 0,
  // is the mouse at their cross right now (bedienung.js)? Then they are meant, not what is below
  isAtCross = () => false;
function checkNotesPointer() {
  const box = noteBoard.getBoundingClientRect(),
    isOver =
      pointer.x > box.left - 8 &&
      pointer.x < box.right + 8 &&
      pointer.y > box.top - 8 &&
      pointer.y < box.bottom + 8;
  clearTimeout(notesTimer);
  if (isOver && !userStroke && !isAtCross()) {
    if (performance.now() > notesFreshUntil) noteBoard.classList.add('durch');
  } else notesTimer = setTimeout(() => noteBoard.classList.remove('durch'), 350);
}
{
  const base = handlers.maus;
  handlers.maus = message => {
    base(message);
    checkNotesPointer();
    checkEdgePointer();
  };
}
new MutationObserver(updateRest).observe(bubble, { attributes: true, attributeFilter: ['class'] });
new MutationObserver(updateRest).observe(card, { attributes: true, attributeFilter: ['class'] });
// klein: it should be out of sight during this. First one still reads how long it takes
handlers.wo = message => {
  clearInterval(whereTimer);
  whereTimer = message.an ? setInterval(reportWhere, 200) : 0;
  lastWhere = '';
  if (message.an) reportWhere();
  if (
    keepsDistance !== !!message.platz ||
    String(besideSize || '') !== String(message.neben || '')
  ) {
    keepsDistance = !!message.platz;
    besideSize = message.neben || null;
    placeAll();
  }
  const wasQuiet = isQuiet;
  isQuiet = !!message.an && !!message.klein;
  if (isQuiet && !wasQuiet) quietFrom = performance.now() + 7500;
  if (wasQuiet !== isQuiet) updateRest();
};
// it does not draw there then
handlers.zettel_wo = message => {
  const box = noteBoard.getBoundingClientRect();
  answer({
    art: 'zettel_wo',
    nr: message.nr,
    ok: true,
    kasten: [box.left, box.top, box.right, box.bottom].map(value =>
      Math.round(value * devicePixelRatio),
    ),
  });
};
window.befehl = message => {
  const handler = Object.hasOwn(handlers, message.art) && handlers[message.art];
  if (handler) handler(message);
  else console.warn('unbekannt', message.art);
};
blob.size = 120;
applyPosition();
addEventListener('resize', () => {
  if (!movingFrom) handlers.schirm(currentScreen);
});
// A trace for "it looks as if dark squares were eating the picture": Chromium reports by itself
// when an image took too long, and the graphics card when it lost a surface. If all is well,
// nothing happens here. stage.py fetches it every three seconds (PULSE). The page cannot see a
// missing tile, only these two harbingers.
window.ausfall = { bilder: 0, ms: 0, weg: 0 };
// Every surface on the graphics card (figure, model, magnifier) signs in and out here. If the card
// takes one away, the log says which, how many are still alive and when it is back; and once the
// name of the card.
window.grafik = (() => {
  const alive = new Set(),
    lost = new Set(),
    log = details => console.log('GRAFIK:' + JSON.stringify({ ...details, lebend: alive.size }));
  let cardName = '';
  return {
    add(who, canvas, gl) {
      alive.add(canvas);
      canvas.addEventListener('webglcontextlost', () => {
        if (!alive.delete(canvas)) return;
        ausfall.weg++;
        lost.add(who);
        log({ was: 'kontext_weg', flaeche: who });
      });
      const wasLost = lost.delete(who);
      if (wasLost) log({ was: 'kontext_da', flaeche: who });
      if (who !== 'modell') BOARD_FORMS.onCardBack();
      if (cardName && !wasLost) return;
      const extension = gl.getExtension('WEBGL_debug_renderer_info'),
        name = String(
          gl.getParameter(extension ? extension.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '',
        );
      // after the driver restarts, another card may draw, at worst the processor
      if (name && name !== cardName) {
        cardName = name;
        log({ was: 'grafikkarte', karte: name });
      }
    },
    // on purpose: no loss
    remove(canvas) {
      alive.delete(canvas);
    },
  };
})();
try {
  new PerformanceObserver(list => {
    if (drawings.childElementCount)
      for (const entry of list.getEntries())
        if (entry.duration >= 100) {
          ausfall.bilder++;
          ausfall.ms = Math.max(ausfall.ms, Math.round(entry.duration));
        }
  }).observe({ type: 'long-animation-frame' });
} catch {}
window.bereit = true;
