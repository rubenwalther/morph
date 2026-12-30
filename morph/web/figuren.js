// The liquid body (morph.js) on the stage: states and signs of light as always, plus colour and
// movement when something changes.
// Persistent on: it draws itself out into a line, flies a lying eight twice and gathers again;
// after that a colour moves slowly through it. Every new round: once more. Folder mode on, quota
// used up, a long task done, a chat connected: one gesture each.
// Without a graphics card everything stays with the drawn drop (dirigent-blob.js), which also
// remains in the page for its buttons and signs.
const FIGURE_TAGS = { morph: 'dirigent-morph', aurora: 'dirigent-aurora' },
  applied = {}; // applied: what the body shows right now, for the next one
let skin = { who: 'morph', move: 'bogen', look: 'auto' },
  figureBody = createFigure('morph');
function createFigure(who) {
  const element = document.createElement(FIGURE_TAGS[who]);
  element.isCalm = reducedMotion;
  return element;
}
const apply = (name, value) => {
  applied[name] = value;
  figureBody[name] = value;
};
let look = {},
  lastFlags = {},
  gladSince = 0,
  round = '';
function updateTint() {
  const material = flight ? figureBody.palette : '';
  if (document.documentElement.dataset.stoff !== material)
    document.documentElement.dataset.stoff = material; // what its buttons are made of (bedienung.css)
  const has = name => figure.classList.contains(name);
  figureBody.tint =
    { confirm: 'gelb', error: 'rot', stopped: 'grau' }[figureState] ||
    (has('ruht')
      ? 'mond'
      : has('persistent')
        ? 'violett'
        : look.fable
          ? 'gold'
          : figureState === 'thinking' && +look.stufe > 0
            ? 'tief'
            : 'mint');
  figureBody.sign = blob.getAttribute('zeichen') || '';
  figureBody.isFlowing =
    has('persistent') && !has('ruht') && !['confirm', 'error', 'stopped'].includes(figureState);
  figureBody.effort = +look.stufe || 0;
  figureBody.wake();
}
// Only when it is switched on.
function gestureOnce(key, isOn, gesture) {
  const wasOn = lastFlags[key];
  lastFlags[key] = isOn;
  if (isOn && !wasOn) figureBody.gesture(gesture);
}
{
  const previous = { ...handlers },
    after = (name, handler) => {
      handlers[name] = message => {
        previous[name](message);
        handler(message);
        updateTint();
      };
    };
  const liquidBody = {
    flow: (vx, vy) => figureBody.flow(penGrip ? 0 : vx, penGrip ? 0 : vy),
    set level(value) {
      figureBody.level = value;
    },
    pointTo: (x, y) => {
      const length = x === undefined ? 0 : Math.hypot(x, y),
        scale = length > 1 ? Math.min(1, 68 / length) : 0;
      figureBody.pointTo(length ? x * scale : 0, length ? y * scale : 0);
    },
  };
  const host = {
    visibleSize: () => 120 * (figure.classList.contains('klein') ? SMALL_SCALE : figureScale),
    place: () => [figureAt.x, figureAt.y],
    goal: () => [figureGoal.x, figureGoal.y],
    onHidden: () => onGone(),
    onDetached: () => {
      onEdgeFree();
      if (flight && !isInTransit()) {
        if (isDragged()) flight.hold(figureAt.x, figureAt.y);
        else flight.leftEdge();
      }
    },
    moveTo: (x, y) => {
      if (restMode === 'weg' && !isInTransit()) peekAt = [x, y];
      else {
        peekAt = null;
        figureAt.x = x;
        figureAt.y = y;
      }
      applyPosition();
    },
    onWatch: isOn => {
      figure.classList.toggle('kuppe', isOn);
    },
    onFree: (vx, vy) => {
      figureAt.vx = vx;
      figureAt.vy = vy;
      updateSmall();
      if (flight) flight.leftEdge();
      startAnimation();
    },
    onChange: () => {
      figure.classList.toggle('inkante', isInTransit());
      if (flight) flight.updateClasses();
      onEdgeChange();
    },
  };
  const createHideout = () => {
    // Every body goes into the edge in its own way.
    if (skin.who === 'morph') return new figureBody.constructor.Hideout(figureBody, host);
    const edge = new AuroraEdge(figureBody, host);
    figureBody.companion = {
      get state() {
        return edge.state;
      },
      step: dt => (edge.state !== 'da' ? edge.step(dt) : flight ? flight.step(dt) : false),
    };
    return edge;
  };
  const RETRY_MS = 300,
    MAX_RETRY_MS = 300000,
    PROVEN_MS = 60000,
    slot = document.createComment('Körper');
  // since: how long this body has been there. isOrphaned: it was just lost, and the drop is still
  // waiting in its place.
  let wanted = 'morph',
    attempt = 0,
    since = 0,
    retryTimer = 0,
    isOrphaned = false;
  const wear = body => {
    figureBody = body;
    body.size = 120;
    slot.before(body);
    figure.classList.add('fluessig');
    activeBody = liquidBody;
    hideout = createHideout();
    clearTimeout(retryTimer);
    since = performance.now();
    body.addEventListener('weg', () => {
      releasePen();
      if (flight) {
        flight.dispose();
        flight = null;
      }
      body.remove();
      body.dispose();
      figure.classList.remove('fluessig', 'inkante');
      activeBody = blob;
      hideout = null;
      if (restMode === 'weg') onGone();
      else figureGoal = { x: figureAt.x, y: figureAt.y };
      isOrphaned = true;
      if (performance.now() - since > PROVEN_MS) attempt = 0;
      retry();
    });
  };
  const retry = () => {
    // Twice as late every time: if the card keeps taking it away, it must not flicker. If there was
    // never a surface here, it ends after ten attempts.
    if (attempt > 9 && !since) return;
    clearTimeout(retryTimer);
    retryTimer = setTimeout(
      () => {
        if (putOn(wanted)) return applyStyle();
        if (isOrphaned) {
          isOrphaned = false;
          if (!restMode) goHome(true);
        }
        retry();
      },
      Math.min(RETRY_MS * 2 ** attempt++, MAX_RETRY_MS),
    );
  };
  const putOn = who => {
    // false: the card gives no surface right now, everything stays as it is.
    const before = figureBody;
    if (before.works && skin.who === who) return true;
    const body = createFigure(who);
    if (!body.works) return false;
    releasePen();
    // Its surface goes back at once: there is only ever one for the figure.
    if (before.works) {
      if (isInTransit()) hideout.detach();
      if (flight) {
        flight.dispose();
        flight = null;
      }
      if (before.scale) before.scale = 1;
      before.pointTo();
      before.flow(0, 0);
      if (hideout.state !== 'da') {
        const peeksAt = peekAt;
        hideout.detach();
        peekAt = peeksAt;
      }
      before.remove();
      before.dispose();
    }
    skin.who = who;
    wear(body);
    Object.assign(body, applied);
    body.state = figureState;
    updateTint();
    if (!reducedMotion)
      body.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, easing: 'ease-out' });
    clearTimeout(homeTimer);
    if (who === 'aurora') flight = new AuroraFlight(body);
    refitSize();
    if (restMode === 'weg') {
      chooseEdge('weg');
      onGone();
    } else if (flight) flight.appearAtHome();
    else {
      figureGoal = { x: figureAt.x, y: figureAt.y };
      goHome(true);
    }
    body.prepare();
    updateRest();
    updateCovered();
    return true;
  };
  const applyStyle = () => {
    if (skin.who === 'aurora') {
      figureBody.look = skin.look;
      if (flight && Object.hasOwn(AURORA_MOVES, skin.move)) flight.home.style = skin.move;
    }
    updateTint();
  };
  // {wer: 'morph' or 'aurora', bewegung: bogen, tropfen or strom, look: auto, perle or aurora}:
  // counts at once, a new move from the next flight on.
  handlers.skin = message => {
    skin = { who: skin.who, move: message.bewegung || skin.move, look: message.look || skin.look };
    wanted = Object.hasOwn(FIGURE_TAGS, message.wer) ? message.wer : 'morph';
    if (!putOn(wanted)) retry();
    applyStyle();
  };
  after('zustand', () => {
    if (flight) flight.updateState();
    else if (figureBody.works) figureBody.state = figureState;
    // it goes on already
    if (['listening', 'confirm', 'error', 'stopped'].includes(figureState)) gladSince = 0;
    if (gladSince && figureState === 'idle') {
      const isRecent = performance.now() - gladSince < 60000;
      gladSince = 0;
      if (isRecent) figureBody.gesture('haken');
    }
  });
  after('karte', () => {
    if (flight) flight.updateState();
    else if (figureBody.works) figureBody.state = figureState;
  });
  after('karte_weg', () => {});
  after('schirm', () => {
    if (figureBody.works) figureBody.resize();
  });
  after('tippe', () => (flight ? flight.press() : figureBody.press()));
  after('zug', () => {
    if (flight) flight.press();
  });
  after('persistent', message => {
    const number = (String(message.text || '').match(/\d+/) || [''])[0];
    if (message.an && lastFlags.persistent && number && number !== round && round)
      figureBody.gesture('unendlich');
    round = number;
    gestureOnce('persistent', !!message.an, 'unendlich');
  });
  after('chat', message => gestureOnce('chat', !!message.an, 'zwei'));
  after('modus', message => {
    apply('helperCount', clamp(+message.schwarm || 0, 0, 4));
    gestureOnce('ruht', !!message.ruht, 'mond');
    gestureOnce('ordner', !!message.ordner, 'mappe');
  });
  handlers.denkt = message => apply('isPondering', !!message.an);
  handlers.aussehen = message => {
    look = message;
    apply('isAsleep', !!message.schlaeft);
    updateTint();
  };
  // Usually the result is spoken first: then after that.
  handlers.geschafft = () => {
    if (figureState === 'idle') figureBody.gesture('haken');
    else gladSince = performance.now() || 1;
  };
  figure.append(slot);
  if (figureBody.works) {
    wear(figureBody);
    updateTint();
    figureBody.prepare();
  } else retry();
}

// Appearance (0.9.0). Everything that only concerns the look is here and wraps the functions of the
// stage instead of changing them.

// Dark, light or classic (the board as up to v8, everything else as in dark). The colours of the 3D
// models: on a light background they have to be richer, otherwise it looks like a negative. The
// models hold on to these lists, which is why they are changed in place.
const MODEL_COLORS = {
  dunkel: {
    mint: [0.373, 0.851, 0.776],
    gelb: [0.961, 0.722, 0.239],
    rot: [1, 0.45, 0.44],
    blau: [0.45, 0.66, 1],
    weiss: [0.8, 0.8, 0.8],
  },
  hell: {
    mint: [0.1, 0.62, 0.54],
    gelb: [0.95, 0.62, 0.1],
    rot: [0.86, 0.27, 0.27],
    blau: [0.18, 0.45, 0.88],
    weiss: [0.83, 0.83, 0.83],
  },
  klassisch: {
    mint: [0.247, 0.89, 0.8],
    gelb: [1, 0.7, 0.23],
    rot: [1, 0.36, 0.42],
    blau: [0.49, 0.74, 1],
    weiss: [0.87, 0.9, 0.93],
  },
};
function setBoardTheme(name) {
  const theme = Object.hasOwn(MODEL_COLORS, name) ? name : 'dunkel';
  document.documentElement.dataset.tafel = theme;
  for (const [name, color] of Object.entries(MODEL_COLORS[theme]))
    PART_COLORS[name].splice(0, 3, ...color);
  apply('isDark', theme !== 'hell');
  updateTint(); // Aurora is stronger in the dark, her buttons too; Morph stays the same
  if (theme === 'klassisch') document.fonts?.load('30px "Morph Hand"');
  checkBackground();
  for (const e of drawings.children) if (e.model) e.model.redraw();
}

// The writing beside the figure: what it is doing (stand), the routine, the connected chat.
const labels = [$('stand'), $('anlauf'), $('chatzeichen')];
let statusFront = 0,
  brightnessGrid = null;
function keepLabelsOnScreen() {
  // Stays on the screen even if the figure sits at the edge.
  for (const label of labels)
    if (label.half) {
      const shift = Math.round(
        clamp(figureAt.x, label.half + 8, innerWidth - label.half - 8) - figureAt.x,
      );
      if (shift !== label.shift) {
        label.shift = shift;
        label.style.setProperty('--ruck', shift + 'px');
      }
    }
}
function measureLabel(label, width) {
  label.half = width / 2;
  keepLabelsOnScreen();
  checkBackground();
}
function showStatus(text) {
  // At most 40 characters; two lines on top of each other fade softly into one another; empty means
  // away.
  const box = $('stand'),
    full = String(text || '').trim(),
    shown = full.length > 40 ? full.slice(0, 39).trimEnd() + '…' : full,
    before = box.children[statusFront],
    next = box.children[1 - statusFront];
  if (before.classList.contains('da') ? before.textContent === shown : !shown) return;
  before.classList.remove('da');
  figure.classList.toggle('steht', !!shown);
  if (!shown) return;
  next.textContent = shown;
  next.classList.add('da');
  statusFront = 1 - statusFront;
  measureLabel(box, next.offsetWidth);
}
// How light is it below this writing? The main program can send a rough grid (only numbers from 0
// to 255, no image). If it is light enough everywhere or dark enough everywhere, the writing stays
// pale, otherwise it becomes strong. It never has an outline (colours in buehne.css).
function checkBackground() {
  const values = [];
  if (brightnessGrid)
    for (const label of labels) {
      if (!label.half || !(label.classList.contains('da') || label.querySelector('.da'))) continue;
      const box = label.getBoundingClientRect(),
        x = figureAt.x + (label.shift || 0),
        { columns, rows, cells } = brightnessGrid,
        columnAt = pixel => clamp(Math.floor((pixel / innerWidth) * columns), 0, columns - 1),
        rowAt = pixel => clamp(Math.floor((pixel / innerHeight) * rows), 0, rows - 1);
      for (let row = rowAt(box.top); row <= rowAt(box.bottom); row++)
        for (let column = columnAt(x - label.half); column <= columnAt(x + label.half); column++)
          values.push(cells[row * columns + column]);
    }
  if (!values.length) {
    figure.classList.remove('ruhiger-grund');
    delete figure.dataset.grund;
    return;
  }
  figure.dataset.grund =
    values.reduce((sum, value) => sum + value, 0) / values.length > 127 ? 'hell' : 'dunkel';
  // from there on the pale writing has at least 4.5 to 1
  figure.classList.toggle('ruhiger-grund', Math.min(...values) >= 238 || Math.max(...values) <= 57);
}
function setBrightnessGrid(message) {
  const columns = message.breite | 0,
    rows = message.hoehe | 0,
    isValid =
      columns > 0 &&
      rows > 0 &&
      columns * rows <= 4096 &&
      Array.isArray(message.werte) &&
      message.werte.length === columns * rows &&
      message.werte.every(value => Number.isFinite(value));
  brightnessGrid = isValid ? { columns, rows, cells: message.werte } : null;
  checkBackground();
}
const previousPlace = applyPosition;
applyPosition = () => {
  previousPlace();
  keepLabelsOnScreen();
  if (!isAnimating) checkBackground();
};

// A short answer: the bubble grows with the words.
let isNewBubble = false,
  bubbleBefore = null; // is there a new text, and how large was the bubble before?
const previousWords = setWords;
setWords = text => {
  bubbleBefore =
    bubble.classList.contains('da') && !bubble.classList.contains('unterschrift')
      ? { width: bubble.offsetWidth, height: bubble.offsetHeight }
      : null;
  isNewBubble = true;
  stopReading();
  previousWords(text);
  const words = [...bubble.children],
    interval = Math.min(48, 950 / Math.max(words.length, 1));
  words.forEach((word, i) => {
    // The first word is already on its way when the bubble is seen: never an empty dark box.
    word.style.animationDelay = (i ? Math.round(80 + i * interval) : -100) + 'ms';
  });
};
function fitBubble() {
  // As wide as the longest line: otherwise there would be much empty space beside balanced lines.
  bubble.querySelector('.grund')?.remove();
  bubble.classList.remove('waechst', 'spricht');
  bubble.style.width = '';
  const words = [...bubble.children];
  if (!words.length) return;
  const style = getComputedStyle(bubble),
    left = Math.min(...words.map(word => word.offsetLeft)),
    right = Math.max(...words.map(word => word.offsetLeft + word.offsetWidth));
  bubble.style.width =
    Math.ceil(right - left + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 1) +
    'px';
}
const previousPlaceBeside = placeBeside;
placeBeside = (element, instantly) => {
  if (element !== bubble) return previousPlaceBeside(element, instantly);
  const wasCaption = element.classList.contains('unterschrift');
  if (isNewBubble) fitBubble();
  previousPlaceBeside(element, instantly);
  const isCaption = element.classList.contains('unterschrift');
  // As a caption the sentence breaks differently.
  if (wasCaption !== isCaption) {
    fitBubble();
    previousPlaceBeside(element, instantly);
  }
  if (isNewBubble) {
    isNewBubble = false;
    if (isCaption) readAlong();
    else growBubble();
  }
};
// The path is calculated once (a damped spring) and then runs without a script. The text itself is
// in its place from the start. If the figure sits to the right of it only the height grows:
// otherwise the words would slip away while reading.
function growBubble() {
  const words = [...bubble.children],
    background = document.createElement('div'),
    growsRight = bubble.classList.contains('links'),
    before = bubbleBefore;
  // The box of the last sentence is still there: what has room in it takes the place of the old
  // words at once, otherwise it would be empty for a few pictures.
  if (before)
    for (const word of words) {
      if (
        word.offsetLeft + word.offsetWidth > before.width ||
        word.offsetTop + word.offsetHeight > before.height
      )
        break;
      word.style.animationDelay = '-200ms';
    }
  background.className = 'grund';
  bubble.append(background);
  bubble.classList.add('waechst');
  if (reducedMotion || !words.length) return;
  const style = getComputedStyle(bubble),
    paddingRight = parseFloat(style.paddingRight),
    paddingBottom = parseFloat(style.paddingBottom),
    fullWidth = bubble.offsetWidth,
    fullHeight = bubble.offsetHeight,
    places = words.map(word => ({
      time: parseFloat(word.style.animationDelay) || 0,
      right: word.offsetLeft + word.offsetWidth,
      top: word.offsetTop,
      bottom: word.offsetTop + word.offsetHeight,
    }));
  const duration = places.at(-1).time + 420,
    frames = [];
  let width = 0,
    height = 0,
    widthSpeed = 0,
    heightSpeed = 0,
    index = 0,
    reach = 0;
  for (let time = 0; time <= duration; time += 16) {
    // The bubble is always a little ahead of the word.
    while (index + 1 < places.length && places[index + 1].time <= time + 150) index++;
    if (places[index].top > places[0].top) reach = fullWidth;
    else reach = Math.max(reach, places[index].right + paddingRight);
    const targetWidth = growsRight || before ? fullWidth : Math.min(fullWidth, reach),
      targetHeight = Math.min(fullHeight, places[index].bottom + paddingBottom);
    if (!time) {
      width = before ? before.width : targetWidth;
      height = before ? before.height : targetHeight;
    }
    for (let step = 0; step < 4; step++) {
      widthSpeed += ((targetWidth - width) * 260 - widthSpeed * 32) * 0.004;
      width += widthSpeed * 0.004;
      heightSpeed += ((targetHeight - height) * 260 - heightSpeed * 32) * 0.004;
      height += heightSpeed * 0.004;
    }
    frames.push({ width: width.toFixed(1) + 'px', height: height.toFixed(1) + 'px' });
  }
  frames.push({ width: fullWidth + 'px', height: fullHeight + 'px' });
  Object.assign(background.style, {
    [growsRight ? 'left' : 'right']: 'auto',
    bottom: 'auto',
    width: fullWidth + 'px',
    height: fullHeight + 'px',
  });
  background.animate(frames, { duration, easing: 'linear' }).onfinish = () =>
    // after that it lies exactly below the sentence again, whatever its size
    background.removeAttribute('style');
}

// The sentence below the board for reading along. The main program only reports when a sentence can
// be heard. When each word is due follows from its length. How long the last sentence really took
// is revealed by the next sign (a new sentence or the end of speaking), and the next one is timed
// by that.
let msPerChar = 62,
  reading = { ab: 0, lang: 0 },
  readTimers = [];
function stopReading() {
  readTimers.forEach(clearTimeout);
  readTimers = [];
  if (reading.startedAt && reading.length > 15)
    msPerChar = clamp(
      0.5 * msPerChar + (0.5 * (performance.now() - reading.startedAt)) / reading.length,
      40,
      100,
    );
  reading = { startedAt: 0, length: 0 };
}
const highlightAll = () => {
  for (const word of bubble.querySelectorAll('span')) word.classList.add('gesagt');
};
function readAlong() {
  if (reducedMotion) return;
  bubble.classList.add('spricht');
  if (figureState === 'speaking') startReadAlong();
  // silent, or the voice is off: fully readable at once
  else readTimers.push(setTimeout(highlightAll, 500));
}
function startReadAlong() {
  readTimers.forEach(clearTimeout);
  reading = { startedAt: performance.now(), length: bubble.textContent.length };
  let time = 0;
  readTimers = [...bubble.querySelectorAll('span')].map(word => {
    const start = time;
    time += word.textContent.length * msPerChar;
    return setTimeout(() => word.classList.add('gesagt'), start);
  });
}
const previousSetState = setState;
setState = state => {
  const wasSpeaking = figureState === 'speaking';
  previousSetState(state);
  if (wasSpeaking && state !== 'speaking') {
    stopReading();
    highlightAll();
  } else if (state === 'speaking' && !reading.startedAt && bubble.classList.contains('spricht'))
    startReadAlong();
};

// The approval card. The hint as a small table: "Escape: verwerfen." becomes "Verwerfen" on the
// left and "Escape" on the right. What is built differently stays a whole sentence.
function asKeyTable(box) {
  const sentences = [[]],
    column = (className, ...parts) => {
      const span = document.createElement('span');
      span.className = className;
      span.append(...parts);
      return span;
    };
  let first = ' erst';
  for (const node of [...box.childNodes])
    if (node.nodeType === 3)
      node.data.split(/(?<=\.)\s+/).forEach((text, i) => {
        if (i) sentences.push([]);
        if (text) sentences.at(-1).push(document.createTextNode(text));
      });
    else sentences.at(-1).push(node);
  box.replaceChildren(
    ...sentences
      .filter(parts => parts.length)
      .map(parts => {
        const last = parts.at(-1),
          match = last.nodeType === 3 && /^(.*): ([^:]+?)\.$/s.exec(last.data);
        if (!match) return column('', column('ganz', ...parts));
        last.data = match[1];
        const row = column('', column('was', match[2]), column('wie' + first, ...parts));
        first = '';
        return row;
      }),
  );
}
// A long draft makes the card wider and gets columns: the keys at the bottom always have to be
// visible. If that is not enough, it says how many characters are missing.
// more characters do not fit into three columns anyway, and measuring even longer ones would halt
// the stage
const MAX_CARD_TEXT = 20000;
// The first characters of a card can be plain words about the command below them (message.worte):
// they stand in ordinary type.
function setCardText(text, inWords) {
  const box = $('ki');
  box.textContent = text.slice(inWords);
  if (!inWords) return;
  const words = document.createElement('span');
  words.className = 'worte';
  words.textContent = text.slice(0, inWords);
  box.prepend(words);
}
function fitCard(content, label, inWords = 0) {
  const text = String(content),
    isTooLong = text.length > MAX_CARD_TEXT,
    steps = ['breit', 'zwei', 'drei'],
    fits = () => card.offsetHeight <= innerHeight - 32;
  card.classList.remove(...steps, 'gekappt');
  setCardText(text.slice(0, MAX_CARD_TEXT), inWords);
  if (isTooLong) card.classList.add('drei');
  else
    for (const step of steps) {
      if (fits()) return;
      card.classList.remove(...steps);
      card.classList.add(step);
    }
  if (!isTooLong && fits()) return;
  let low = 0,
    high = Math.min(text.length, MAX_CARD_TEXT);
  card.classList.add('gekappt');
  $('kr').textContent = '…';
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    setCardText(text.slice(0, middle) + '…', inWords);
    if (fits()) low = middle;
    else high = middle - 1;
  }
  setCardText(text.slice(0, low) + '…', inWords);
  const missing = String(text.length - low).replace(/\B(?=(\d{3})+$)/g, '’');
  $('kr').textContent = label ? String(label).replace('{n}', missing) : `… +${missing}`;
}

// Helpers: a frame around the window in which each of them works, as with Morph itself. fenster:
// left, top, right, bottom in screen pixels, optional. Without it there is only the card at the
// top.
let helpers = [],
  helperTimer = 0;
const helperFrames = new Map();
function showHelperFrames() {
  const shown = new Set();
  for (const helper of helpers) {
    const [left, top] = toPage(helper.fenster[0], helper.fenster[1]),
      [right, bottom] = toPage(helper.fenster[2], helper.fenster[3]),
      visibleLeft = Math.max(left, 0),
      visibleTop = Math.max(top, 0),
      visibleRight = Math.min(right, innerWidth),
      visibleBottom = Math.min(bottom, innerHeight),
      name = String(helper.name || '');
    let key = name;
    while (shown.has(key)) key += ' '; // two equal names: two frames all the same
    if (visibleRight - visibleLeft < 80 || visibleBottom - visibleTop < 48) continue; // on the other screen
    let frame = helperFrames.get(key);
    shown.add(key);
    if (!frame) {
      frame = document.createElement('div');
      const label = document.createElement('span');
      label.append(document.createElement('b'), '');
      frame.append(label);
      helperFrames.set(key, frame);
      document.body.append(frame);
    }
    frame.className =
      'helferrahmen ' + (CHIP_STATES.includes(helper.zustand) ? helper.zustand : 'arbeitet');
    Object.assign(frame.style, {
      left: visibleLeft + 'px',
      top: visibleTop + 'px',
      width: visibleRight - visibleLeft + 'px',
      height: visibleBottom - visibleTop + 'px',
    });
    frame.firstChild.firstChild.textContent = name;
    frame.firstChild.lastChild.data = String(helper.text || '');
  }
  for (const [name, frame] of helperFrames)
    if (!shown.has(name)) {
      frame.remove();
      helperFrames.delete(name);
    }
}
const previousObstacles = obstacles;
obstacles = () =>
  previousObstacles().concat(
    [...helperFrames.values()].map(frame => frame.firstChild.getBoundingClientRect()),
  );

// Measuring again. What the page has measured and kept only counts for this font on this screen. If
// the embedded font only arrives after the first sentence, or the user makes it larger while
// something is shown, it measures again: otherwise lines would break in the wrong place or run over
// the edge.
let lastCard = null,
  lastScreen = '';
function remeasure(instantly) {
  // instantly (true): the stage has moved, so nothing glides over from the old place.
  if (bubble.classList.contains('da')) {
    const isReading = bubble.classList.contains('spricht');
    fitBubble();
    bubble.classList.toggle('spricht', isReading);
    placeBeside(bubble, instantly === true);
  }
  if (lastCard && card.classList.contains('da')) {
    fitCard(lastCard.inhalt ?? '', lastCard.rest, lastCard.worte);
    placeBeside(card, instantly === true);
  }
  fitPrompt();
  placeNotes();
  for (const label of labels)
    if (label.half) measureLabel(label, (label.querySelector('.da') || label).offsetWidth);
}
document.fonts?.addEventListener('loadingdone', remeasure);

// Messages: the known ones with the new look, plus three new ones.
{
  const previous = { ...handlers };
  handlers.karte = message => {
    const wasOpen = card.classList.contains('da'),
      border = $('kl'),
      shortened =
        typeof message.inhalt === 'string'
          ? message.inhalt.slice(0, MAX_CARD_TEXT)
          : message.inhalt;
    lastCard = message;
    previous.karte({ ...message, inhalt: shortened });
    asKeyTable($('kh'));
    fitCard(message.inhalt ?? '', message.rest, message.worte);
    placeBeside(card, !wasOpen);
    // Aurora stays at home. If the card has room neither above nor beside her, she moves aside
    if (flight) flight.goHome(true);
    border.getAnimations().forEach(animation => animation.cancel());
    card.classList.toggle('zaehlt', !!message.sekunden);
    // the yellow border runs down like a clock
    if (message.sekunden && !reducedMotion)
      border.animate([{ strokeDashoffset: 0 }, { strokeDashoffset: 100 }], {
        duration: message.sekunden * 1000,
        fill: 'forwards',
      });
  };
  handlers.chips = message => {
    previous.chips(message);
    clearTimeout(helperTimer);
    const list = Array.isArray(message.chips) ? message.chips.slice(0, 8).filter(Boolean) : [];
    helpers = list.filter(
      chip =>
        Array.isArray(chip.fenster) &&
        chip.fenster.length === 4 &&
        chip.fenster.every(Number.isFinite),
    );
    showHelperFrames();
    // the card at the top stays that long as well
    if (list.length && list.every(chip => ['fertig', 'fehler', 'gestoppt'].includes(chip.zustand)))
      helperTimer = setTimeout(() => {
        helpers = [];
        showHelperFrames();
      }, 12000);
  };
  handlers.schirm = message => {
    if (message.links !== currentScreen.links || message.oben !== currentScreen.oben)
      brightnessGrid = null;
    previous.schirm(message);
    showHelperFrames();
    const screen = [message.links, message.oben, innerWidth, innerHeight].join();
    if (screen !== lastScreen) {
      lastScreen = screen;
      remeasure(true);
    }
    // The new screen can be smaller: the keys have to stay visible.
    if (lastCard && card.classList.contains('da')) {
      fitCard(lastCard.inhalt ?? '', lastCard.rest, lastCard.worte);
      placeBeside(card, true);
      if (flight) flight.goHome(true);
    }
  };
  for (const [kind, label] of [
    ['persistent', $('anlauf')],
    ['chat', $('chatzeichen')],
  ])
    handlers[kind] = d => {
      previous[kind](d);
      measureLabel(label, label.offsetWidth);
    };
  Object.assign(handlers, {
    stand: message => showStatus(message.text),
    helligkeit: setBrightnessGrid,
    tafel: message => setBoardTheme(message.ton),
  });
}
// right at the start: otherwise the first text would still be measured with the fallback font
for (const weight of [400, 500, 600]) document.fonts?.load(`${weight} 16px "Morph Sans"`);
setBoardTheme(document.documentElement.dataset.tafel);

// An add-on takes the figure's place for a while (morph/addons.py, DECKT).
// "unten" (focus): where the figure stands there is an eclipse below the stage, and its ring of
// light is the clock. While the figure rests it steps back behind it; called, speaking or asking,
// it comes in front.
// "oben" (black hole): it lies above and covers exactly the resting figure, so the figure rests
// below it. s: how long the transition takes, ab: how much later it begins.
let coveredBy = '';
function updateCovered() {
  figure.classList.toggle(
    'finster',
    coveredBy === 'unten' && ['idle', 'stopped'].includes(figureState),
  );
  const wanted =
    coveredBy === 'oben' && ['listening', 'thinking', 'speaking'].includes(figureState)
      ? 'idle'
      : figureState;
  if (blob.state !== wanted) blob.state = wanted;
  if (flight) flight.updateState();
  else if (figureBody.isConnected && figureBody.state !== wanted) figureBody.state = wanted;
}
for (const name of ['zustand', 'karte']) {
  const previous = handlers[name];
  handlers[name] = d => {
    previous(d);
    updateCovered();
  };
}
handlers.deckt = message => {
  coveredBy = message.wie || '';
  figure.style.setProperty('--deckt', `${message.s ?? 0.3}s linear ${message.ab ?? 0}s`);
  updateCovered();
};
