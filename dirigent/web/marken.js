// Marks: circle, frame, arrow or underline at a place on the screen. When Morph points at several
// places in a row, a single mark glides along and changes its shape on the way instead of a new one
// popping up. What it sticks to and when it has to go is decided by dirigent/sticky_marks.py; this
// file only draws. Also here: ripples for clicks, the trace of a drag, and the figure in each mode.
// Comes after buehne.js in the same module and uses its page coordinates, paths, obstacles and
// figure.
const marks = new Map(),
  // number -> mark. Every shape is a single stroke, so each can turn into any other, point by point
  POINTS = 144;
const GLIDE_S = 0.5,
  // period of the spring: calm on the way to the next place, tight when following a window
  FOLLOW_S = 0.2;

function samplePath(path, shape) {
  // Open shapes run there and back on themselves. That makes every shape a loop, and a frame folds
  // into a line instead of knotting up.
  const element = addSvg('path', { d: path }),
    length = element.getTotalLength(),
    points = new Float64Array(2 * POINTS),
    isClosed = shape === 'kreis' || shape === 'rahmen';
  for (let i = 0; i < POINTS; i++) {
    const share = i / (POINTS - 1),
      point = element.getPointAtLength(length * (isClosed ? share : 1 - Math.abs(2 * share - 1)));
    points[2 * i] = point.x;
    points[2 * i + 1] = point.y;
  }
  return points;
}
function pathOf(mark) {
  const spec = mark.spec;
  if (spec.form !== 'haken') return shapePath(spec, mark.number);
  const [x, y] = toPage(spec.x, spec.y);
  return `M${x - 13},${y + 1}Q${x - 8},${y + 5} ${x - 4},${y + 11}Q${x + 3},${y - 5} ${x + 16},${y - 13}`;
}
function polyline(points) {
  let path = `M${points[0].toFixed(1)},${points[1].toFixed(1)}`;
  for (let i = 2; i < points.length; i += 2)
    path += `L${points[i].toFixed(1)},${points[i + 1].toFixed(1)}`;
  return path;
}
function setPath(mark, path) {
  for (const stroke of mark.strokes.children) stroke.setAttribute('d', path);
}
function boxOf(spec) {
  // In page pixels.
  const [x, y] = toPage(spec.x, spec.y),
    [x2, y2] = spec.x2 === undefined ? [x, y] : toPage(spec.x2, spec.y2),
    left = Math.min(x, x2),
    top = Math.min(y, y2),
    right = Math.max(x, x2),
    bottom = Math.max(y, y2);
  return {
    left,
    top,
    right,
    bottom,
    width: Math.max(right - left, 1),
    height: Math.max(bottom - top, 1),
  };
}

// A mark belongs to its window. While that is on the screen where the stage is not, the mark is
// hidden, its label too: that would be clamped to the edge and point at nothing.
const isElsewhere = mark => {
  const box = boxOf(mark.spec),
    x = (box.left + box.right) / 2,
    y = (box.top + box.bottom) / 2;
  return x < 0 || y < 0 || x > innerWidth || y > innerHeight;
};
function updatePresence(mark) {
  updateMarkClass(mark);
  if (mark.label) mark.label.classList.toggle('fremd', isElsewhere(mark));
  if (mark.magnifier)
    for (const element of [mark.magnifier.element, mark.magnifier.answer])
      if (element) element.classList.toggle('fremd', isElsewhere(mark));
}

// For the placement of bubble and figure, what counts is where a mark goes, not where it is flying
// right now. Otherwise the bubble would end up on the target.
const markObstacles = () =>
  [...marks.values()]
    .filter(mark => !mark.isHidden && !isElsewhere(mark))
    .flatMap(mark => [boxOf(mark.spec), magnifierBox(mark), answerBox(mark)].filter(Boolean))
    .map(box => ({
      left: box.left - 16,
      top: box.top - 16,
      right: box.right + 16,
      bottom: box.bottom + 16,
      width: box.width + 32,
      height: box.height + 32,
    }));

// Guiding (dirigent/pointing.py): a stroke on a crowded page is never enough. An enlarged picture of
// the place grows out of the mark and settles below, above or beside it, never on the place itself.
// An arrow leads from the picture to it, and the same mark is drawn on the picture once more.
// Without a picture (a heading, no room) there is only a longer arrow. All of it belongs to the
// mark and moves, disappears and returns with it.
// form.hin: where the text is, in screen pixels. form.lupe: the picture, its section x, y, x2, y2,
// mal (how much larger), ort (where it goes) and striche. antwort: in a few words, what is written
// there; it is a label at the edge of the picture, so that it can still be read when the voice has
// moved on. Aurora turns the picture into a glass (aurora_lupe.js).
function magnifierBox(mark) {
  // In page pixels, known before it is there, so that the figure flies only once.
  const magnifier = mark.spec.lupe;
  if (!magnifier) return null;
  const [left, top] = toPage(magnifier.ort[0], magnifier.ort[1]),
    [right, bottom] = toPage(magnifier.ort[2], magnifier.ort[3]),
    origin = mark.magnifier ? mark.magnifier.origin : mark.spec.von,
    ratio = devicePixelRatio,
    width = right - left,
    height = bottom - top;
  const x = clamp(left + (mark.spec.x - origin[0]) / ratio, 8, innerWidth - width - 8),
    y = clamp(top + (mark.spec.y - origin[1]) / ratio, 8, innerHeight - height - 8);
  return { left: x, top: y, right: x + width, bottom: y + height, width, height };
}
function answerBox(mark) {
  // The label: below the picture, otherwise above it. If both are full it sits on the lower edge.
  // Known before it is there, so that the figure takes its place beside it right away.
  const text = mark.spec.lupe && mark.spec.lupe.antwort,
    answer = mark.magnifier && mark.magnifier.answer,
    anchor = mark.magnifier ? mark.magnifier.box : magnifierBox(mark);
  if (!text || !anchor) return null;
  const width = answer ? answer.offsetWidth : Math.min(420, 36 + 7.8 * text.length),
    height = answer ? answer.offsetHeight : 36,
    x = clamp((anchor.left + anchor.right) / 2 - width / 2, 8, innerWidth - width - 8),
    target = mark.arrow || mark.spec.hin ? boxOf(mark.spec) : anchor,
    isFree = y =>
      y >= 8 && y + height <= floorY() - 6 && (y > target.bottom || y + height < target.top - 4),
    y = [anchor.bottom + 9, anchor.top - height - 9].find(isFree) ?? anchor.bottom - height / 2;
  return { left: x, top: y, right: x + width, bottom: y + height, width, height };
}
const toScreen = (x, y) => [
    x * devicePixelRatio + currentScreen.links,
    y * devicePixelRatio + currentScreen.oben,
  ],
  pathBetween = (mark, shape, from, to) =>
    shapePath({ form: shape, x: from[0], y: from[1], x2: to[0], y2: to[1] }, mark.number);
function textBox(mark) {
  const text = mark.spec.hin,
    dx = mark.spec.x - mark.arrow.origin[0],
    dy = mark.spec.y - mark.arrow.origin[1];
  return boxOf({ x: text[0] + dx, y: text[1] + dy, x2: text[2] + dx, y2: text[3] + dy });
}
function drawIn(strokes, delay) {
  if (!reducedMotion)
    for (const stroke of strokes.children) {
      const length = stroke.getTotalLength();
      stroke.animate(
        [
          { strokeDasharray: `${length} ${length}`, strokeDashoffset: length },
          { strokeDasharray: `${length} ${length}`, strokeDashoffset: 0 },
        ],
        { duration: 300, delay, fill: 'backwards', easing: 'cubic-bezier(.4,0,.3,1)' },
      );
    }
}
function setPaths(strokes, paths) {
  if (strokes.children.length !== 2 * paths.length) {
    strokes.replaceChildren();
    for (const className of ['k', 's'])
      for (const path of paths) addSvg('path', { class: className, d: path }, strokes);
  } else
    [...strokes.children].forEach((stroke, index) =>
      stroke.setAttribute('d', paths[index % paths.length]),
    );
}
function placeArrow(mark) {
  // To the text on the page, never onto it: from the edge of the picture, otherwise from the free
  // space below (near the bottom: above).
  const arrow = mark.arrow,
    target = textBox(mark),
    box = mark.magnifier && mark.magnifier.box,
    gap = mark.spec.form === 'kreis' ? 16 : 9;
  let from, to;
  if (box) {
    const isBelow = box.top >= target.bottom,
      isVertical = isBelow || box.bottom <= target.top,
      anchorX =
        mark.spec.lupe && mark.spec.lupe.rund
          ? (box.left + box.right) / 2
          : clamp((target.left + target.right) / 2, box.left + 26, box.right - 26),
      anchorY = clamp((target.top + target.bottom) / 2, box.top + 20, box.bottom - 20),
      isRight = box.left >= target.right;
    from = isVertical
      ? [anchorX, isBelow ? box.top : box.bottom]
      : [isRight ? box.left : box.right, anchorY];
    to = isVertical
      ? [
          clamp(anchorX, target.left, target.right),
          isBelow ? target.bottom + gap : target.top - 5 - (gap > 9 ? 9 : 0),
        ]
      : [
          isRight ? target.right + gap : target.left - gap,
          clamp(anchorY, target.top, target.bottom),
        ];
    arrow.offset = [
      from[0] - target.left,
      from[1] - target.top,
      to[0] - target.left,
      to[1] - target.top,
    ];
    // The picture is gone already, the arrow stays where it was.
  } else if (arrow.offset) {
    from = [target.left + arrow.offset[0], target.top + arrow.offset[1]];
    to = [target.left + arrow.offset[2], target.top + arrow.offset[3]];
  } else {
    const anchorX = (target.left + target.right) / 2,
      isBelow = target.bottom + 130 < innerHeight,
      direction = anchorX + 80 < innerWidth ? 1 : -1;
    from = [anchorX + 46 * direction, isBelow ? target.bottom + 112 : target.top - 112];
    to = [anchorX, isBelow ? target.bottom + gap + 3 : target.top - gap];
    arrow.offset = [
      from[0] - target.left,
      from[1] - target.top,
      to[0] - target.left,
      to[1] - target.top,
    ];
  }
  setPaths(arrow.strokes, [pathBetween(mark, 'pfeil', toScreen(...from), toScreen(...to))]);
}
function addArrow(mark, delay) {
  if (!mark.spec.hin || mark.arrow) return;
  mark.arrow = { strokes: addSvg('g', {}, drawings), origin: mark.spec.von, offset: null };
  updateMarkClass(mark);
  placeArrow(mark);
  drawIn(mark.arrow.strokes, delay);
}
function addGuide(mark) {
  if (mark.magnifier || mark.arrow) return;
  if (mark.spec.lupe && String(mark.spec.lupe.bild).startsWith('data:image/')) addMagnifier(mark);
  else {
    removeMagnifier(mark);
    addArrow(mark, 0);
  }
}
function pageColor(image) {
  // The most frequent colour of the section, which is the background of the page. The picture fades
  // into it at the edge instead of ending in the middle of a letter.
  try {
    const canvas = document.createElement('canvas'),
      width = (canvas.width = 96),
      height = (canvas.height = 24),
      ctx = canvas.getContext('2d', { willReadFrequently: true }),
      counts = new Map();
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(image, 0, 0, width, height);
    const pixels = ctx.getImageData(0, 0, width, height).data;
    for (let i = 0; i < pixels.length; i += 4) {
      const key = [pixels[i] >> 3, pixels[i + 1] >> 3, pixels[i + 2] >> 3].join(),
        sums = counts.get(key) || [0, 0, 0, 0];
      [1, pixels[i], pixels[i + 1], pixels[i + 2]].forEach((value, index) => {
        sums[index] += value;
      });
      counts.set(key, sums);
    }
    const [count, ...channels] = [...counts.values()].reduce((best, sums) =>
      sums[0] > best[0] ? sums : best,
    );
    // a photo has no background: its edge stays hard
    return count > 0.3 * width * height
      ? `rgb(${channels.map(value => Math.round(value / count)).join()})`
      : '';
  } catch {
    return '';
  }
}
function addMagnifier(mark) {
  // mark.previousMagnifier: the one of the last place, still open (transitionFrom in
  // aurora_lupe.js); this one grows out of it. Until then it belongs to the mark, and removing the
  // mark's magnifier removes it too.
  const previous = mark.previousMagnifier;
  mark.previousMagnifier = null;
  const source = mark.spec.lupe,
    element = document.createElement('div'),
    image = document.createElement('img');
  element.className = 'lupe';
  image.alt = '';
  image.src = source.bild;
  element.append(image);
  drawings.before(element);
  mark.magnifier = {
    element,
    strokes: addSvg('g', {}, drawings),
    answer: null,
    origin: mark.spec.von,
    box: null,
    isSettled: false,
  };
  if (typeof source.antwort === 'string' && source.antwort) {
    const answer = (mark.magnifier.answer = document.createElement('div'));
    answer.className = 'antwort';
    answer.textContent = source.antwort;
    element.after(answer);
  }
  placeMagnifier(mark);
  updateMarkClass(mark);
  const onReady = () => {
    if (previous) {
      previous.element.remove();
      previous.strokes.remove();
    }
    if (!mark.magnifier || mark.magnifier.element !== element) return;
    const background = flight ? '' : pageColor(image);
    if (background) {
      element.style.backgroundColor = background;
      element.classList.add('blatt');
    }
    element.classList.add('da');
    mark.magnifier.isSettled = true;
    placeMagnifier(mark);
    if (flight) addGlass(mark, true, previous);
    if (bubble.classList.contains('da')) placeBeside(bubble);
    if (!mark.magnifier) return;
    addArrow(mark, previous ? 700 : 460);
    const answer = mark.magnifier.answer;
    if (answer)
      setTimeout(() => answer.classList.add('da'), reducedMotion ? 0 : previous ? 760 : 480);
    if (reducedMotion || (previous && mark.magnifier.glass)) return;
    const [left, top] = toPage(source.x, source.y),
      [right, bottom] = toPage(source.x2, source.y2),
      box = mark.magnifier.box; // it grows out of the place
    element.animate(
      [
        {
          transform: `translate(${(left + right) / 2 - (box.left + box.right) / 2}px,${(top + bottom) / 2 - (box.top + box.bottom) / 2}px) scale(${1 / source.mal})`,
          opacity: 0.2,
        },
        { opacity: 1, offset: 0.35 },
        { transform: 'none' },
      ],
      { duration: 520, easing: 'cubic-bezier(.3,.7,.2,1)' },
    );
    drawIn(mark.magnifier.strokes, 460);
  };
  image.decode().then(onReady, onReady);
}
function placeMagnifier(mark) {
  const source = mark.spec.lupe,
    { element, strokes, origin } = mark.magnifier,
    box = (mark.magnifier.box = magnifierBox(mark)),
    ratio = devicePixelRatio,
    text = mark.spec.hin || [mark.spec.x, mark.spec.y, mark.spec.x2, mark.spec.y2],
    dx = mark.spec.x - origin[0],
    dy = mark.spec.y - origin[1],
    textBoxNow = boxOf({ x: text[0] + dx, y: text[1] + dy, x2: text[2] + dx, y2: text[3] + dy });
  applyMagnifierBox(mark);
  element.classList.toggle('fremd', isElsewhere(mark));
  const answerAt = answerBox(mark);
  if (answerAt)
    Object.assign(mark.magnifier.answer.style, {
      left: answerAt.left + 'px',
      top: answerAt.top + 'px',
    });
  if (
    Math.min(box.right, textBoxNow.right) > Math.max(box.left, textBoxNow.left) &&
    Math.min(box.bottom, textBoxNow.bottom) > Math.max(box.top, textBoxNow.top)
  ) {
    mark.spec.lupe = null;
    return removeMagnifier(mark);
  }
  redrawGlassIfRescaled(mark); // the window moved to the edge, and it would lie on the place
  const toMagnified = (x, y) =>
    toScreen(
      box.left + ((x - source.x) / ratio) * source.mal,
      box.top + ((y - source.y) / ratio) * source.mal,
    );
  if (mark.magnifier.isSettled)
    setPaths(
      strokes,
      (source.rund ? [] : source.striche || []).map(stroke =>
        pathBetween(
          mark,
          source.strichform || mark.spec.form,
          toMagnified(stroke[0], stroke[1]),
          toMagnified(stroke[2], stroke[3]),
        ),
      ),
    );
}
function placeGuide(mark) {
  if (mark.magnifier) placeMagnifier(mark);
  if (mark.arrow) placeArrow(mark);
}
function fadeOut(elements, instantly) {
  for (const element of elements) {
    element.classList.remove('da');
    element.classList.add('weg');
    if (instantly) element.remove();
    else setTimeout(() => element.remove(), 220);
  }
}
function removeMagnifier(mark, instantly) {
  const both = [mark.magnifier, mark.previousMagnifier];
  mark.magnifier = mark.previousMagnifier = null;
  for (const magnifier of both)
    if (magnifier)
      fadeOut([magnifier.element, magnifier.strokes, magnifier.answer].filter(Boolean), instantly);
}
function removeGuide(mark, instantly) {
  removeMagnifier(mark, instantly);
  const arrow = mark.arrow;
  mark.arrow = null;
  if (arrow) fadeOut([arrow.strokes], instantly);
}

// Movement: a damped spring per point. A new target on the way keeps the momentum.
const gliding = new Set();
let lastGlideFrame = 0,
  glideFrame = 0;
function glide(mark, path, period) {
  mark.path = path;
  mark.targets = samplePath(path, mark.spec.form);
  if (reducedMotion || mark.isHidden) {
    gliding.delete(mark);
    mark.points = mark.targets.slice();
    mark.velocities.fill(0);
    return setPath(mark, path);
  }
  let fromX = 0,
    fromY = 0,
    toX = 0,
    toY = 0;
  const count = POINTS;
  for (let i = 0; i < 2 * count; i += 2) {
    fromX += mark.points[i] / count;
    fromY += mark.points[i + 1] / count;
    toX += mark.targets[i] / count;
    toY += mark.targets[i + 1] / count;
  }
  const distance = Math.hypot(toX - fromX, toY - fromY) || 1,
    dirX = (toX - fromX) / distance,
    dirY = (toY - fromY) / distance;
  let reach = 1;
  for (let i = 0; i < 2 * count; i += 2)
    reach = Math.max(
      reach,
      Math.abs((mark.points[i] - fromX) * dirX + (mark.points[i + 1] - fromY) * dirY),
    );
  // What lies in front goes ahead, the rest follows, so the mark stretches in flight like the
  // figure. When following a window it stays rigid.
  const stiffness = ((2 * Math.PI) / period) ** 2,
    lag = period === FOLLOW_S ? 0 : 0.3 * Math.min(distance / 160, 1);
  for (let i = 0; i < count; i++)
    mark.stiffness[i] =
      stiffness *
      (1 +
        (lag * ((mark.points[2 * i] - fromX) * dirX + (mark.points[2 * i + 1] - fromY) * dirY)) /
          reach);
  gliding.add(mark);
  if (!glideFrame) {
    lastGlideFrame = performance.now();
    glideFrame = requestAnimationFrame(stepGlides);
  }
}
function stepGlides(now) {
  const step = Math.min(Math.max((now - lastGlideFrame) / 1000, 0.001), 0.034) / 3;
  lastGlideFrame = now;
  for (const mark of gliding) {
    const { points, velocities, targets, stiffness } = mark;
    let rest = 0;
    for (let i = 0; i < POINTS; i++) {
      const spring = stiffness[i],
        damping = 1.84 * Math.sqrt(spring); // damping 0.92: arrives without bouncing
      for (let j = 2 * i; j < 2 * i + 2; j++) {
        for (let round = 0; round < 3; round++) {
          velocities[j] += (spring * (targets[j] - points[j]) - damping * velocities[j]) * step;
          points[j] += velocities[j] * step;
        }
        rest = Math.max(rest, Math.abs(targets[j] - points[j]), Math.abs(velocities[j]) / 14);
      }
    }
    if (rest < 0.5) {
      gliding.delete(mark);
      points.set(targets);
      velocities.fill(0);
      setPath(mark, mark.path);
    } else setPath(mark, polyline(points));
  }
  // costs nothing once everything is at rest
  glideFrame = gliding.size ? requestAnimationFrame(stepGlides) : 0;
}

// Setting, gliding, fading.
function createMark(spec, duration) {
  const mark = {
    id: spec.id,
    number: ((parseInt(String(spec.id).slice(1), 10) || 0) % 997) + 1,
    strokes: addSvg('g', {}, drawings),
    spec,
    points: null,
    velocities: new Float64Array(2 * POINTS),
    stiffness: new Float64Array(POINTS),
    targets: null,
    path: '',
    isHidden: false,
    isFaded: false,
    drawing: 0,
    label: null,
    magnifier: null,
    previousMagnifier: null,
    arrow: null,
    timer: 0,
  };
  marks.set(mark.id, mark);
  updateMarkClass(mark);
  expireAfter(mark, duration);
  return mark;
}
function updateMarkClass(mark) {
  for (const strokes of [
    mark.strokes,
    mark.magnifier && mark.magnifier.strokes,
    mark.arrow && mark.arrow.strokes,
  ])
    if (strokes)
      strokes.setAttribute(
        'class',
        `zeiger${mark.spec.farbe ? ' f-' + mark.spec.farbe : ''}${mark.isFaded ? ' leise' : ''}${mark.isHidden ? ' fort' : ''}${isElsewhere(mark) ? ' fremd' : ''}`,
      );
}
// A safety net in case the main program is gone.
function expireAfter(mark, duration) {
  clearTimeout(mark.timer);
  mark.timer = setTimeout(() => removeMark(mark), duration || FADE_MS);
}
function removeMark(mark, instantly) {
  // Leaves the list at once and the screen in a good tenth of a second.
  clearTimeout(mark.timer);
  gliding.delete(mark);
  mark.drawing++;
  if (marks.get(mark.id) === mark) marks.delete(mark.id);
  if (pointedMark === mark.id) {
    pointedMark = '';
    pointAtMark();
  }
  if (flight && flight.work.mark === mark) flight.work.goHome();
  removeLabel(mark, instantly);
  removeGuide(mark, instantly);
  if (mark.spec.hin && mayGoHome()) goHome();
  mark.strokes.classList.add('weg');
  if (instantly) mark.strokes.remove();
  else setTimeout(() => mark.strokes.remove(), 200);
}
function removeLabel(mark, instantly) {
  clearTimeout(mark.labelTimer);
  const label = mark.label;
  mark.label = null;
  if (!label) return;
  label.classList.remove('da');
  if (instantly) label.remove();
  else setTimeout(() => label.remove(), 220);
}
function addLabel(mark, delay) {
  removeLabel(mark);
  if (!mark.spec.text) return;
  const label = (mark.label = document.createElement('div'));
  label.className = 'schild zeiger';
  label.textContent = mark.spec.text;
  document.body.append(label);
  placeLabel(mark);
  // only when the mark is nearly there
  mark.labelTimer = setTimeout(() => {
    label.classList.add('da');
    if (bubble.classList.contains('da')) placeBeside(bubble);
  }, delay);
}
function placeLabel(mark) {
  const label = mark.label,
    spec = mark.spec;
  if (!label) return;
  label.classList.toggle('fremd', isElsewhere(mark));
  const box = boxOf(spec),
    [x, y] = toPage(spec.x, spec.y),
    isArrow = spec.form === 'pfeil',
    above = box.top - label.offsetHeight - 18,
    // below an underline: what it is about stands above it
    labelTop = isArrow
      ? y + (y <= box.top + 1 ? -40 : 12)
      : spec.form === 'unterstrich'
        ? box.bottom + 14
        : above;
  label.style.left = clamp(isArrow ? x : box.left, 8, innerWidth - label.offsetWidth - 8) + 'px';
  label.style.top =
    clamp(labelTop < 8 ? box.bottom + 18 : labelTop, 8, innerHeight - label.offsetHeight - 8) +
    'px';
}
// Also adds the label that is still missing when drawing was interrupted.
const refreshLabel = mark => {
  if (mark.label) placeLabel(mark);
  else if (mark.spec.text && !mark.isFaded) addLabel(mark, 0);
};
const stepBeside = mark => {
  if (isElsewhere(mark)) return pointAtMark();
  const answer = answerBox(mark);
  if (answer)
    for (const [side, extra] of [
      ['bottom', 14],
      ['height', 14],
    ])
      answer[side] += extra; // her tip must not touch the label
  const near = mark.spec.neben,
    box = boxOf(near ? { x: near[0], y: near[1], x2: near[2], y2: near[3] } : mark.spec);
  moveBesideDrawing(
    Object.assign(
      [box, magnifierBox(mark), answer]
        .filter(Boolean)
        .map(box => ({ getBoundingClientRect: () => box })),
      { isPointerOnly: true },
    ),
  );
  pointAtMark(mark);
};
function fadeInInk(mark) {
  for (const className of ['k', 's'])
    addSvg('path', { class: className, d: mark.path }, mark.strokes);
  mark.strokes.animate([{ opacity: 0 }, { opacity: 0, offset: 0.35 }, {}], {
    duration: 420,
    easing: 'ease-out',
  });
}
// For a moment one sees what is meant, then she steps aside.
const stepBesideAfterFraming = (mark, framing) =>
  framing.then(framed => {
    if (framed)
      flight.work.soon(0.6, () => {
        if (marks.get(mark.id) === mark && !mark.isHidden && !isElsewhere(mark))
          flight.work.stepBesideMark(mark);
        else flight.work.goHome();
      });
  });
async function drawByHand(mark) {
  // The figure draws the first mark with its pen.
  const drawing = ++mark.drawing,
    isStale = () => drawing !== mark.drawing;
  mark.path = pathOf(mark);
  mark.targets = samplePath(mark.path, mark.spec.form);
  mark.points = mark.targets.slice();
  // Aurora becomes the frame around the place instead of drawing it. The ink appears by itself
  // meanwhile, because nobody waits for it.
  const framing = flight && flight.work.frameMark(mark);
  if (framing) fadeInInk(mark);
  else await drawStroke(mark.strokes, mark.path, isStale);
  movePen(); // also when interrupted: otherwise the figure would stay stuck there with its tip out
  if (isStale()) return pointAtMark();
  if (framing) stepBesideAfterFraming(mark, framing);
  else stepBeside(mark);
  addLabel(mark, 0);
  if (mark.spec.hin)
    setTimeout(
      () => {
        if (marks.get(mark.id) === mark) addGuide(mark);
      },
      reducedMotion ? 0 : 280,
    ); // first one sees the place on the page, then the picture grows out of it
}
function setMark(spec, duration) {
  spec.von = [spec.x, spec.y];
  // spec.von: what form.hin and form.lupe.ort refer to. If the window scrolls before both appear,
  // that is included.
  const source = spec.aus && marks.get(spec.aus);
  if (!source) return createMark(spec, duration);
  let mark = source,
    previous = null;
  // The old one stays as a trace, and the new one detaches from it.
  if (source.isFaded) {
    mark = createMark(spec, duration);
    mark.points = source.points.slice();
    for (const className of ['k', 's'])
      addSvg('path', { class: className, d: source.path }, mark.strokes);
  } else {
    marks.delete(source.id);
    previous = spec.lupe ? transitionFrom(mark) : null;
    if (previous) {
      if (mark.magnifier.answer) fadeOut([mark.magnifier.answer]);
      mark.magnifier = null;
    }
    removeGuide(mark);
    mark.previousMagnifier = previous;
    mark.id = spec.id;
    mark.spec = spec;
    marks.set(mark.id, mark);
    mark.drawing++;
    mark.isHidden = false;
    mark.strokes.style.opacity = '';
    for (const stroke of mark.strokes.children) stroke.style.strokeDasharray = 'none';
    updateMarkClass(mark);
    expireAfter(mark, duration);
  }
  const framing = flight && flight.work.frameMark(mark);
  addLabel(mark, reducedMotion ? 0 : 260);
  glide(mark, pathOf(mark), GLIDE_S);
  if (framing) stepBesideAfterFraming(mark, framing);
  else stepBeside(mark);
  movePen();
  setTimeout(
    () => {
      if (marks.get(mark.id) === mark && mark.spec === spec) addGuide(mark);
    },
    reducedMotion || previous ? 0 : GLIDE_S * 1000,
  );
  return null;
}
async function setMarks(message) {
  for (const id of message.weg || []) {
    const mark = marks.get(id);
    if (mark) removeMark(mark);
  }
  for (const id of message.leise || []) {
    const mark = marks.get(id);
    if (mark) {
      mark.isFaded = true;
      updateMarkClass(mark);
      removeLabel(mark);
      removeGuide(mark);
    }
  }
  // what glides starts at once; new ones are drawn one after the other
  const fresh = (message.setze || []).map(spec => setMark(spec, message.dauer_ms)).filter(Boolean);
  for (const mark of fresh) if (marks.get(mark.id) === mark) await drawByHand(mark);
  if (mayGoHome()) goHome();
}
function removeMarks(ids, instantly) {
  for (const mark of [...marks.values()])
    if (!ids || ids.includes(mark.id)) removeMark(mark, instantly);
  if (ids) return;
  pointedMark = '';
  pointAtMark();
  for (const element of document.querySelectorAll('.welle, #tafel .zug')) element.remove();
}
// The stage is on another screen or has another scaling.
function rebuildMarks() {
  for (const mark of marks.values()) {
    placeGuide(mark);
    if (!mark.points || !mark.strokes.children.length) continue;
    mark.drawing++;
    mark.path = pathOf(mark);
    mark.targets = samplePath(mark.path, mark.spec.form);
    mark.points = mark.targets.slice();
    mark.velocities.fill(0);
    gliding.delete(mark);
    setPath(mark, mark.path);
    refreshLabel(mark);
    updatePresence(mark);
  }
}

// Pointing and confirming in guided mode.
function pointAtMark(justDrawn) {
  // justDrawn: the mark she has just drawn. Aurora points at that too until she flies home.
  const mark = pointedMark ? marks.get(pointedMark) : flight && justDrawn;
  figure.classList.toggle('zeigt', !!pointedMark && !!mark);
  if (!mark || mark.isHidden || isElsewhere(mark))
    return flight ? flight.lookAt(null) : activeBody.pointTo();
  const box = boxOf(mark.spec);
  if (flight)
    return flight.lookAt([
      clamp(figureGoal.x, box.left, box.right),
      clamp(figureGoal.y, box.top, box.bottom),
    ]);
  activeBody.pointTo(
    clamp(figureGoal.x, box.left, box.right) - figureGoal.x,
    clamp(figureGoal.y, box.top, box.bottom) - figureGoal.y,
  );
}
function pulse(mark) {
  // Breathes once: "here".
  if (reducedMotion || !mark) return;
  mark.strokes.animate(
    [
      { transform: 'scale(1)' },
      { transform: 'scale(1.07)', offset: 0.4 },
      { transform: 'scale(1)' },
    ],
    { duration: 620, easing: 'cubic-bezier(.4,0,.3,1)' },
  );
}
function onHit(mark) {
  // The user has clicked: the mark gives way and steps back until the next place is known.
  if (!mark) return;
  mark.isFaded = false;
  mark.strokes.style.opacity = 0.4;
  setTimeout(() => {
    mark.strokes.style.opacity = '';
  }, 6000);
  removeLabel(mark);
  if (!reducedMotion)
    mark.strokes.animate(
      [
        { transform: 'scale(1)' },
        { transform: 'scale(.93)', offset: 0.35 },
        { transform: 'scale(1)' },
      ],
      { duration: 300, easing: 'cubic-bezier(.3,0,.3,1)' },
    );
}
function showCheck(id) {
  // Done: the last mark turns into a small check mark, and after a second everything is gone.
  pointedMark = '';
  pointAtMark();
  let mark = marks.get(id);
  const box = mark
      ? boxOf(mark.spec)
      : {
          left: figureGoal.x + 56,
          right: figureGoal.x + 56,
          top: figureGoal.y - 34,
          bottom: figureGoal.y - 34,
        },
    ratio = devicePixelRatio;
  // At the corner, not on the word.
  const spec = {
    form: 'haken',
    id: id || 'h0',
    x: clamp(box.right + 14, 20, innerWidth - 20) * ratio + currentScreen.links,
    y: clamp(box.top - 6, 20, innerHeight - 20) * ratio + currentScreen.oben,
  };
  if (mark) {
    mark.drawing++;
    mark.strokes.style.opacity = '';
    removeLabel(mark);
    removeGuide(mark);
    mark.spec = spec;
    updateMarkClass(mark);
    for (const stroke of mark.strokes.children) stroke.style.strokeDasharray = 'none';
    glide(mark, pathOf(mark), GLIDE_S * 0.8);
  } else {
    mark = createMark(spec, 1600);
    mark.path = pathOf(mark);
    mark.targets = samplePath(mark.path, mark.spec.form);
    mark.points = mark.targets.slice();
    drawStroke(mark.strokes, mark.path, () => !marks.has(mark.id), 240).then(() => {
      movePen();
      pointAtMark();
    });
  }
  expireAfter(mark, 1500);
}

// Small movements when Morph acts itself.
function ripple(x, y, delay = 0) {
  const [pageX, pageY] = toPage(x, y);
  if (pageX < 0 || pageY < 0 || pageX > innerWidth || pageY > innerHeight) return; // on the other screen
  const ring = document.createElement('i');
  ring.className = 'welle';
  ring.style.left = pageX + 'px';
  ring.style.top = pageY + 'px';
  document.body.append(ring);
  if (reducedMotion) {
    ring.style.scale = '.5';
    setTimeout(() => ring.remove(), 260);
    return;
  }
  ring.animate(
    [
      { transform: 'scale(.2)', opacity: 1 },
      { opacity: 0.85, offset: 0.45 },
      { transform: 'scale(1)', opacity: 0 },
    ],
    { duration: 560, delay, easing: 'cubic-bezier(.16,.7,.3,1)', fill: 'both' },
  ).onfinish = () => ring.remove();
}
function showDrag(message) {
  if (reducedMotion) return ripple(message.x2, message.y2);
  const [x, y] = toPage(message.x, message.y),
    [x2, y2] = toPage(message.x2, message.y2),
    length = Math.hypot(x2 - x, y2 - y) || 1;
  for (const className of ['zug rand', 'zug']) {
    const line = addSvg(
      'path',
      {
        class: className,
        d: `M${x},${y}L${x2},${y2}`,
        'stroke-dasharray': `${length} ${length + 20}`,
      },
      drawings,
    );
    line.animate(
      [
        { strokeDashoffset: length + 10, opacity: 1 },
        { strokeDashoffset: 0, opacity: 1, offset: 0.42 },
        { strokeDashoffset: -length - 10, opacity: 0 },
      ],
      { duration: 620, easing: 'cubic-bezier(.4,0,.3,1)', fill: 'both' },
    ).onfinish = () => line.remove();
  }
  ripple(message.x2, message.y2, 250);
}

// The figure in each mode.
const helperDots = $('helfer');
let askingSign = '';
function setSign(sign) {
  // A light in the glass: a question mark while it waits for a yes, a moon when the quota is used
  // up.
  askingSign = sign;
  const shown = askingSign || (figure.classList.contains('ruht') ? 'mond' : '');
  if (shown) blob.setAttribute('zeichen', shown);
  else blob.removeAttribute('zeichen');
}
function setMode(message) {
  figure.classList.toggle('ordner', !!message.ordner);
  figure.classList.toggle('ruht', !!message.ruht);
  setSign(askingSign);
  const helpers = clamp(+message.schwarm || 0, 0, 4);
  figure.classList.toggle('schwarm', helpers > 0);
  if (helpers > helperDots.children.length)
    helperDots.append(
      ...Array.from({ length: helpers - helperDots.children.length }, () =>
        document.createElement('i'),
      ),
    );
  [...helperDots.children].forEach((dot, i) => {
    if (i < helpers) dot.classList.remove('weg');
    else dot.classList.add('weg');
  });
}

Object.assign(handlers, {
  marken: message => {
    setMarks(message).catch(error => console.warn('Marke', error));
  },
  marke_lage: message => {
    const mark = marks.get(message.id);
    if (!mark || !mark.points) return;
    Object.assign(mark.spec, { x: message.x, y: message.y, x2: message.x2, y2: message.y2 });
    if (mark.magnifier || mark.arrow) placeGuide(mark);
    else if (mark.spec.hin) addGuide(mark);
    mark.drawing++;
    for (const stroke of mark.strokes.children) stroke.style.strokeDasharray = 'none';
    glide(mark, pathOf(mark), FOLLOW_S);
    refreshLabel(mark);
    updatePresence(mark);
    if (flight && flight.work.isOn && flight.work.mark === mark) flight.work.markMoved(mark);
    else if (!message.fluechtig) stepBeside(mark);
  },
  marke_sicht: message => {
    const mark = marks.get(message.id);
    if (!mark) return;
    mark.isHidden = !message.an;
    updateMarkClass(mark);
    for (const element of [
      mark.label,
      mark.magnifier && mark.magnifier.element,
      mark.magnifier && mark.magnifier.answer,
    ])
      if (element) element.classList.toggle('fort', mark.isHidden);
    if (pointedMark === mark.id) pointAtMark();
  },
  marken_weg: message => removeMarks(message.ids, message.sofort),
  // Mark and arrow stay on the page for now, the figure flies home.
  lupe_weg: message => {
    const mark = marks.get(message.id);
    if (!mark) return;
    mark.spec.lupe = null;
    removeMagnifier(mark);
    if (pointedMark === mark.id) {
      pointedMark = '';
      pointAtMark();
    }
    if (mayGoHome()) goHome();
  },
  // This comes first, then the next sentence.
  fuehrung: message => {
    pointedMark = message.marke || '';
    pointAtMark();
    if (message.puls) pulse(marks.get(pointedMark));
    if (!pointedMark) {
      bubble.classList.remove('da');
      if (mayGoHome()) goHome();
    }
  },
  getroffen: message => onHit(marks.get(message.id)),
  haken: message => showCheck(message.id),
  tippe: message => {
    ripple(message.x, message.y);
    if (message.wie === 'doppel') ripple(message.x, message.y, 130);
  },
  zug: showDrag,
  modus: setMode,
});
