// The board: formulas, matrices, tables, nets, sketches and graphs, drawn by the same hand as
// circles and arrows.
// What goes where is computed by dirigent/board.py (in font sizes, checked); here comes the ink.
// Every form gets a box x,y to x2,y2 and fits itself into it. isInstant: the order is outdated,
// finish at once. Text only goes in as text, never as HTML.
// Lengths in em are font sizes: 1 em is the size of the writing in this form.
// This file is put into the same module before buehne.js and uses toPage, clamp, flyTo, wait,
// smoothOpen, figureAt and reducedMotion from there.
// the board as up to v8: handwriting, frames drawn by hand, a line below the title
const isClassic = () => document.documentElement.dataset.tafel === 'klassisch';
const addSvg = (tag, attributes, parent) => {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const name in attributes) element.setAttribute(name, attributes[name]);
  if (parent) parent.append(element);
  return element;
};
function formBox(form) {
  const [x, y] = toPage(form.x ?? 0, form.y ?? 0),
    [x2, y2] = toPage(form.x2 ?? 0, form.y2 ?? 0);
  return {
    left: Math.min(x, x2),
    top: Math.min(y, y2),
    right: Math.max(x, x2),
    bottom: Math.max(y, y2),
  };
}
async function runProgress(duration, isInstant, onProgress) {
  const start = performance.now();
  // the time of the image, not the one at which the program got its turn: otherwise every image
  // would run at another speed
  let now = start;
  for (let progress = 0; progress < 1; ) {
    progress =
      duration > 0 && !reducedMotion && !movingFrom && !isInstant()
        ? clamp((now - start) / duration, 0, 1)
        : 1;
    onProgress(progress);
    if (progress < 1) now = await new Promise(requestAnimationFrame);
  }
}
const penTip = document.createElement('div');
penTip.id = 'spitze';
penTip.setAttribute('aria-hidden', 'true');
document.body.append(penTip);
function movePen(x, y) {
  // Where the ink flows right now; without arguments: the pen is gone.
  if (x === undefined) releasePen();
  penTip.classList.toggle('an', x !== undefined && !reducedMotion);
  updateSmall();
  if (x !== undefined) penTip.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
}
// Pen and figure go along.
const leadPen = (x, y, isInstant) => {
  if (!isInstant()) {
    movePen(x, y);
    guidePen(x, y, x + 40, y + 40);
  }
};
async function drawStroke(group, path, isInstant, duration, className = '') {
  // directly on a window instead of on the board: a light colour with a dark rim
  if (group.parentNode === drawings && !group.board) group.classList.add('frei');
  // done at once: measuring its length costs most while a corner is being dragged
  if (isInstant())
    return ['k', 's'].map(ink => addSvg('path', { d: path, class: `${ink} ${className}` }, group));
  const strokes = ['k', 's'].map(ink =>
      addSvg('path', { d: path, class: `${ink} ${className}` }, group),
    ),
    length = strokes[0].getTotalLength(),
    isFine = duration !== undefined;
  for (const stroke of strokes) {
    stroke.style.strokeDasharray = length;
    stroke.style.strokeDashoffset = length;
  }
  if (!reducedMotion && !isInstant() && !isFine) {
    const start = strokes[0].getPointAtLength(0);
    guidePen(start.x, start.y, start.x + 40, start.y + 40);
    await wait(170);
  }
  await runProgress(isFine ? duration : clamp(length * 0.75, 260, 950), isInstant, progress => {
    const eased = progress < 0.5 ? 2 * progress * progress : 1 - 2 * (1 - progress) ** 2;
    for (const stroke of strokes) stroke.style.strokeDashoffset = length * (1 - eased);
    if (!isInstant()) {
      const point = strokes[0].getPointAtLength(length * eased);
      leadPen(point.x, point.y, isInstant);
    }
  });
  // what is dashed stays dashed
  for (const stroke of strokes) stroke.style.strokeDasharray = stroke.style.strokeDashoffset = '';
  return strokes;
}

// Writing.
function fillText(label, text) {
  // x^2, x_1, A^{-1}: superscript and subscript; a _ in the middle of a name (max_rounds) stays
  // what it is.
  let shift = 0,
    from = 0;
  const source = String(text).replace(/\u2010/g, '-'),
    pattern =
      /\^(?:\{([^}]*)\}|(\S))|(?<=(?:^|[^\p{L}\d_])\p{L})_(?:\{([^}]*)\}|([\p{L}\d]))(?![\p{L}\d])/gu;
  const addPart = (part, level) => {
    if (!part) return;
    const span = addSvg('tspan', {}, label);
    span.textContent = part;
    if (level) span.setAttribute('style', 'font-size:.64em');
    const dy = level - shift;
    if (dy) span.setAttribute('dy', (level ? dy / 0.64 : dy) + 'em');
    shift = level;
  };
  for (const match of source.matchAll(pattern)) {
    addPart(source.slice(from, match.index), 0);
    addPart(match[1] ?? match[2] ?? match[3] ?? match[4], match[0][0] === '^' ? -0.42 : 0.2);
    from = match.index + match[0].length;
  }
  addPart(source.slice(from), 0);
}
function addText(group, text, className = '') {
  const label = addSvg('text', { class: className, 'font-size': 40 }, group);
  fillText(label, text);
  label.style.clipPath = 'inset(-40% 110% -40% -10%)';
  return label;
}
const TEXT_WIDTHS = new Map();
function textWidth(label) {
  // Width in em, while the writing still measures 40. The same text is only measured once.
  const key = `${label.getAttribute('class')}|${label.children.length}|${isClassic()}|${label.textContent}`;
  let width = document.fonts.status === 'loaded' ? TEXT_WIDTHS.get(key) : undefined;
  if (width === undefined) {
    width = label.getComputedTextLength() / 40;
    if (document.fonts.status === 'loaded') {
      if (TEXT_WIDTHS.size > 3000) TEXT_WIDTHS.clear();
      TEXT_WIDTHS.set(key, width);
    }
  }
  return width;
}
function positionText(label, x, y, em, anchor = 'middle', maxWidth = 0) {
  // maxWidth: at most this wide, otherwise the writing gets smaller.
  if (maxWidth) em = Math.min(em, maxWidth / Math.max(textWidth(label), 0.1));
  for (const [name, value] of [
    ['x', x],
    ['y', y + em * 0.34],
    ['font-size', em],
    ['text-anchor', anchor],
  ])
    label.setAttribute(name, value);
  return em;
}
function highlightExponent(tree) {
  // If a formula has exactly one exponent, that is usually the idea (v², c², (1+p)^n): the exponent
  // and its base are mint.
  if (isClassic()) return tree;
  let count = 0;
  const countIn = branch => {
    for (const node of branch)
      if (Array.isArray(node)) {
        if (node[0] === 'hoch') count++;
        node.slice(1).forEach(child => {
          if (Array.isArray(child)) countIn(child);
        });
      }
  };
  countIn(tree);
  if (count !== 1) return tree;
  const walk = branch => {
    const result = [];
    for (const node of branch) {
      if (!Array.isArray(node)) {
        result.push(node);
        continue;
      }
      if (node[0] === 'hoch') {
        const before = result.at(-1),
          match = typeof before === 'string' ? /^([\s\S]*?)(\p{L})$/u.exec(before) : null;
        if (match) {
          result.pop();
          if (match[1]) result.push(match[1]);
          result.push(['mint', [match[2], node]]);
        } else result.push(/\)$/.test(before) ? ['mint', [node]] : node);
        continue;
      }
      result.push(node.map((child, i) => (i && Array.isArray(child) ? walk(child) : child)));
    }
    return result;
  };
  return walk(tree);
}
async function writeText(label, isInstant, duration) {
  return writeTexts([label], isInstant, duration);
}
async function writeTexts(labels, isInstant, duration) {
  // Several texts of one line in one go, the pen runs across once.
  if (isInstant()) {
    for (const label of labels) label.style.clipPath = 'none';
    return;
  }
  const boxes = labels.map(label => label.getBBox()),
    left = Math.min(...boxes.map(box => box.x)),
    right = Math.max(...boxes.map(box => box.x + box.width)),
    top = Math.min(...boxes.map(box => box.y)),
    height = Math.max(...boxes.map(box => box.y + box.height)) - top;
  await runProgress(duration, isInstant, progress => {
    const x = left + (right - left) * progress;
    labels.forEach((label, i) => {
      const share = boxes[i].width ? (x - boxes[i].x) / boxes[i].width : 1;
      label.style.clipPath =
        progress >= 1 || share >= 1
          ? 'none'
          : `inset(-40% ${(100 - 110 * Math.max(share, 0)).toFixed(1)}% -40% -10%)`;
    });
    if (!isInstant()) {
      const y = top + height * (0.55 + 0.16 * Math.sin((progress * (right - left)) / 5));
      movePen(x, y);
      guidePen(x, y, x + 40, top + height + 30);
    }
  });
}
const writingTime = (count, each, min, max) => clamp(count * each, min, max);
function popEmoji(group, emoji, x, y, em, isInstant) {
  // An emoji jumps in with a small spring.
  const label = addSvg(
    'text',
    { class: 'emoji', 'font-size': em, 'text-anchor': 'middle', x, y: y + em * 0.36 },
    group,
  );
  label.textContent = emoji;
  if (!reducedMotion && !isInstant()) {
    label.style.transformBox = 'fill-box';
    label.style.transformOrigin = 'center';
    label.animate([{ opacity: 0, transform: 'scale(.5)' }, {}], {
      duration: 260,
      easing: 'cubic-bezier(.34,1.4,.64,1)',
    });
  }
}

// Building blocks.
// on a large screen the writing may be larger as well
const screenScale = () => clamp(innerHeight / 900, 1, 2.4);
const centerY = (form, box) =>
  // what starts at the top left stays there even if its box is larger (a later version needs more
  // space)
  form.links && form.gr && form.m
    ? box.top + (form.m[1] * form.gr) / devicePixelRatio / 2
    : (box.top + box.bottom) / 2;
function fitForm(form, group, maxEm = 46) {
  // Font size and top left corner so that form.m (width, height in em) fits into the middle of the
  // box.
  const box = formBox(form),
    em = clamp(
      Math.min((box.right - box.left) / form.m[0], (box.bottom - box.top) / form.m[1]),
      7,
      form.gr ? form.gr / devicePixelRatio : form.frei ? 400 : maxEm * screenScale(),
    );
  group.spots = {};
  if (form.dehnt && form.gr)
    // it takes its whole box, and the writing stays as it is (einteilung.DEHNT)
    return {
      ...box,
      em: form.gr / devicePixelRatio,
      x: box.left,
      y: box.top,
      width: box.right - box.left,
      height: box.bottom - box.top,
    };
  return {
    ...box,
    em,
    x: form.links ? box.left : (box.left + box.right) / 2 - (form.m[0] * em) / 2,
    y: form.links ? box.top : (box.top + box.bottom) / 2 - (form.m[1] * em) / 2,
    width: form.m[0] * em,
    height: form.m[1] * em,
  };
}
async function drawHeading(group, form, area, isInstant) {
  if (!form.titel) return area.y;
  for (const [i, line] of (form.titelzeilen || [form.text]).entries()) {
    const isSubdued = !form.haupt && form.ruhig && /^(netz|skizze|modell)$/.test(form.form),
      label = addText(group, line, isSubdued ? 'klein' : 'titel'),
      [lineHeight, scale] = form.haupt
        ? [1.55, 1.42]
        : isSubdued
          ? [1.2, Math.max(0.92, Math.min((12 * screenScale()) / area.em, 1.3))]
          : [1.3, 1.08];
    positionText(
      label,
      area.x,
      area.y + (form.haupt ? 0.75 : 0.62) * area.em + lineHeight * i * area.em,
      area.em * scale,
      'start',
      area.width,
    );
    await writeText(label, isInstant, writingTime(line.length, 11, 90, 300));
  }
  return area.y + form.titel * area.em;
}
const rememberSpot = (group, key, left, top, right, bottom) => {
  group.spots[key] = { left, top, right, bottom };
};
function roughBox(left, top, right, bottom, corner = 12) {
  corner = Math.min(corner, (right - left) / 4, (bottom - top) / 4);
  return `M${left + corner},${top + 1}L${right - corner},${top}Q${right},${top} ${right},${top + corner}L${right + 1},${bottom - corner}Q${right},${bottom} ${right - corner},${bottom}L${left + corner},${bottom + 1}Q${left},${bottom} ${left},${bottom - corner}L${left - 1},${top + corner}Q${left},${top} ${left + corner + 8},${top - 1}`;
}
async function drawFrame(group, left, top, right, bottom, em, isInstant, duration = 170) {
  // A box with a faint ground in its own colour.
  const fill = addSvg(
    'rect',
    {
      class: 'grund',
      x: left + 1,
      y: top + 1,
      width: Math.max(right - left - 2, 1),
      height: Math.max(bottom - top - 2, 1),
      rx: isClassic() ? Math.min(em * 0.55, 14) : Math.min(em * 0.42, 13),
    },
    group,
  );
  if (!reducedMotion && !isInstant()) fill.animate([{ opacity: 0 }, {}], { duration: 320 });
  const radius = Math.min(em * 0.42, 13),
    corner = (x, y) => `A${radius},${radius} 0 0 1 ${x},${y}`;
  await drawStroke(
    group,
    isClassic()
      ? roughBox(left, top, right, bottom, em * 0.55)
      : `M${left + radius},${top}H${right - radius}${corner(right, top + radius)}V${bottom - radius}${corner(right - radius, bottom)}H${left + radius}${corner(left, bottom - radius)}V${top + radius}${corner(left + radius, top)}Z`,
    isInstant,
    duration,
  );
}
async function drawNodeArea(group, left, top, right, bottom, em, isInstant, isColored = false) {
  // What belongs together lies on a calm area. It is only coloured if the colour says something.
  if (isClassic()) return drawFrame(group, left, top, right, bottom, em, isInstant, 130);
  const radius = Math.min(em * 0.6, 14);
  addSvg(
    'rect',
    {
      class: 'boden',
      x: left,
      y: top,
      width: Math.max(right - left, 1),
      height: Math.max(bottom - top, 1),
      rx: radius,
    },
    group,
  );
  const area = addSvg(
    'rect',
    {
      class: isColored ? 'grund kraeftig' : 'flaeche',
      x: left,
      y: top,
      width: Math.max(right - left, 1),
      height: Math.max(bottom - top, 1),
      rx: radius,
    },
    group,
  );
  if (!reducedMotion && !isInstant()) {
    area.animate([{ opacity: 0 }, {}], { duration: 260 });
    guidePen(left, top, right, bottom);
    await wait(60);
  }
}
// A dot on the line, with a rim in the colour of the board.
function dotOnLine(group, x, y, radius, extraClass = '') {
  return addSvg('circle', { class: 'scheibe sitzt ' + extraClass, cx: x, cy: y, r: radius }, group);
}
async function drawContent(group, content, left, top, right, bottom, em, isInstant) {
  // Symbol and lines, centred.
  const count = content.zeilen.length,
    height = (content.symbol ? 1.75 : 0) + count * 1.3,
    middleX = (left + right) / 2;
  let y = (top + bottom) / 2 - (height * em) / 2;
  if (content.symbol) {
    popEmoji(group, content.symbol, middleX, y + 0.85 * em, em * (count ? 1.45 : 1.9), isInstant);
    y += 1.75 * em;
  }
  const labels = content.zeilen.map((line, i) => {
    const label = addText(group, line);
    positionText(label, middleX, y + (i + 0.5) * 1.3 * em, em, 'middle', right - left - 0.7 * em);
    return label;
  });
  for (const label of labels)
    await writeText(label, isInstant, writingTime(label.textContent.length, 8, 60, 170));
}
const arrowHead = (x, y, angle, size) =>
  `M${x - Math.cos(angle - 0.48) * size},${y - Math.sin(angle - 0.48) * size}L${x},${y}L${x - Math.cos(angle + 0.48) * size},${y - Math.sin(angle + 0.48) * size}`;
const INKS = ['mint', 'gelb', 'blau', 'rot', 'weiss'];

// Formulas: fractions, roots, limits, accents, matrices; the tree comes from dirigent/formula.py.
function textMeter(group, em = 40) {
  // Measures text in em, once per text.
  const label = addSvg('text', { 'font-size': em, opacity: 0 }, group),
    known = new Map();
  return {
    width: text => {
      if (!known.has(text)) {
        label.textContent = text;
        known.set(text, label.getComputedTextLength() / em);
      }
      return known.get(text);
    },
    dispose: () => label.remove(),
  };
}
// A bracket of any height as strokes; side: 1 left, -1 right. Returns [points, width].
function bracketStrokes(sign, x, top, bottom, side) {
  const middle = (top + bottom) / 2,
    isLeft = side > 0,
    width = sign === '{' || sign === '}' ? 0.42 : sign === '‖' ? 0.3 : sign === '|' ? 0.16 : 0.34,
    tips = isLeft ? x + width : x,
    back = isLeft ? x : x + width,
    steps = [...Array(9).keys()].map(i => i / 8);
  const strokes = '()'.includes(sign)
    ? [
        steps.map(step => [
          tips + (back - tips) * 4 * step * (1 - step) * 0.85,
          top + (bottom - top) * step,
        ]),
      ]
    : '{}'.includes(sign)
      ? [
          [
            [tips, top],
            [(tips + back) / 2, top + 0.12],
            [(tips + back) / 2, middle - 0.22],
            [back, middle],
            [(tips + back) / 2, middle + 0.22],
            [(tips + back) / 2, bottom - 0.12],
            [tips, bottom],
          ],
        ]
      : sign === '|'
        ? [
            [
              [x + 0.08, top],
              [x + 0.09, bottom],
            ],
          ]
        : sign === '‖'
          ? [
              [
                [x + 0.06, top],
                [x + 0.07, bottom],
              ],
              [
                [x + 0.22, top],
                [x + 0.23, bottom],
              ],
            ]
          : '⟨⟩'.includes(sign)
            ? [
                [
                  [tips, top],
                  [back, middle],
                  [tips, bottom],
                ],
              ]
            : '⌊⌋'.includes(sign)
              ? [
                  [
                    [back, top],
                    [back, bottom],
                    [tips, bottom],
                  ],
                ]
              : '⌈⌉'.includes(sign)
                ? [
                    [
                      [tips, top],
                      [back, top],
                      [back, bottom],
                    ],
                  ]
                : [
                    [
                      [tips, top],
                      [back, top],
                      [back, bottom],
                      [tips, bottom],
                    ],
                  ];
  return [strokes, width];
}
function layoutFormula(tree, meter) {
  // -> { width, above, below, strokes: [{ text, x, y, scale } or { points }] } around the middle
  // line, in writing order.
  const result = { width: 0, above: 0.6, below: 0.6, strokes: [] },
    openBrackets = [];
  let corner = null; // corner of the last tall bracket: an exponent sits there
  const extend = (above, below) => {
    result.above = Math.max(result.above, above);
    result.below = Math.max(result.below, below);
  };
  const place = (inner, x, y, scale) => {
    for (const stroke of inner.strokes)
      result.strokes.push(
        stroke.points
          ? {
              points: stroke.points.map(([body, innerWidth]) => [
                x + body * scale,
                y + innerWidth * scale,
              ]),
              isMint: stroke.isMint,
            }
          : {
              ...stroke,
              x: x + stroke.x * scale,
              y: y + stroke.y * scale,
              scale: stroke.scale * scale,
            },
      );
    extend(inner.above * scale - y, inner.below * scale + y);
  };
  const stroke = (...points) => result.strokes.push({ points });
  const putText = text => {
    for (const token of text.match(/[()[\]]|[^()[\]]+/g) || []) {
      const width = meter.width(token),
        entry = { text: token, x: result.width, y: 0, scale: 1 };
      if (token === '(' || token === '[') openBrackets.push([result.strokes.length, entry]);
      result.strokes.push(entry);
      result.width += width;
      if ((token === ')' || token === ']') && openBrackets.length) {
        // if there is a fraction in between, both brackets grow along
        const [start, opening] = openBrackets.pop(),
          between = result.strokes.slice(start),
          top = Math.min(
            ...between.map(entry =>
              entry.points
                ? Math.min(...entry.points.map(point => point[1]))
                : entry.y - 0.55 * entry.scale,
            ),
          ),
          bottom = Math.max(
            ...between.map(entry =>
              entry.points
                ? Math.max(...entry.points.map(point => point[1]))
                : entry.y + 0.5 * entry.scale,
            ),
          );
        if (bottom - top > 1.7)
          for (const [bracket, side] of [
            [opening, 1],
            [entry, -1],
          ]) {
            bracket.points = bracketStrokes(
              bracket.text,
              bracket.x + 0.02,
              top - 0.05,
              bottom + 0.05,
              side,
            )[0][0];
            delete bracket.text;
            corner = { top: -top - 0.3, bottom: bottom - 0.35, at: result.width };
          }
      }
    }
  };
  const layOut = branch => layoutFormula(branch, meter);
  for (let i = 0; i < tree.length; i++) {
    const node = tree[i];
    if (typeof node === 'string') {
      putText(node);
      continue;
    }
    const kind = node[0];
    if (kind === 'mint') {
      const body = layOut(node[1]);
      for (const stroke of body.strokes) stroke.isMint = true;
      place(body, result.width, 0, 1);
      result.width += body.width;
      continue;
    }
    if (kind === 'bruch') {
      const numerator = layOut(node[1]),
        denominator = layOut(node[2]),
        width = Math.max(numerator.width, denominator.width) * 0.86 + 0.3,
        x = result.width + 0.1;
      place(
        numerator,
        x + (width - numerator.width * 0.86) / 2,
        -0.12 - numerator.below * 0.86,
        0.86,
      );
      stroke([x, 0], [x + width, isClassic() ? -0.02 : 0]);
      place(
        denominator,
        x + (width - denominator.width * 0.86) / 2,
        0.12 + denominator.above * 0.86,
        0.86,
      );
      result.width += width + 0.2;
    } else if (kind === 'wurzel') {
      const body = layOut(node[1]),
        degree = node[2] && node[2].length ? layOut(node[2]) : null,
        indent = degree ? Math.max(degree.width * 0.5 - 0.1, 0) : 0,
        x = result.width + 0.08 + indent,
        top = -body.above - 0.1,
        bottom = body.below - 0.12;
      if (degree) place(degree, x - indent, Math.min(bottom - 0.95, -0.35), 0.5);
      stroke(
        [x, bottom - 0.55],
        [x + 0.16, bottom - 0.65],
        [x + 0.34, bottom],
        [x + 0.56, top],
        [x + 0.72 + body.width, top - 0.02],
      );
      place(body, x + 0.62, 0, 1);
      extend(-top + 0.1, 0);
      result.width += indent + body.width + 0.85;
    } else if (kind === 'hoch' || kind === 'tief') {
      const scripts = [node];
      if (
        Array.isArray(tree[i + 1]) &&
        /^(hoch|tief)$/.test(tree[i + 1][0]) &&
        tree[i + 1][0] !== kind
      )
        scripts.push(tree[++i]);
      const base = corner && corner.at === result.width ? corner : { top: 0.3, bottom: 0.3 };
      let width = 0;
      for (const [script, inner] of scripts) {
        const scriptLayout = layOut(inner);
        place(
          scriptLayout,
          result.width + 0.02,
          script === 'hoch'
            ? -base.top - scriptLayout.below * 0.3
            : base.bottom + (scriptLayout.above - 0.6) * 0.3,
          0.62,
        );
        width = Math.max(width, scriptLayout.width * 0.62);
      }
      result.width += width + 0.06;
    } else if (kind === 'akzent') {
      const body = layOut(node[2]),
        x = result.width + 0.04,
        top =
          -body.above +
          (body.above <= 0.61
            ? /^[a-zαγεηικμνοπρστυχωφψ]$/.test(String(node[2][0])) && !/[bdfhklt]/.test(node[2][0])
              ? 0.22
              : 0
            : -0.06),
        middleX = x + body.width / 2,
        width = Math.max(body.width, 0.3);
      place(body, x, 0, 1);
      const accent = node[1],
        left = middleX - width / 2,
        right = middleX + width / 2,
        half = Math.min(width / 2, 0.3);
      if (accent === 'strich') stroke([left, top - 0.02], [right, top - 0.04]);
      else if (accent === 'unten') stroke([left, body.below], [right, body.below - 0.02]);
      else if (accent === 'durch') stroke([left, body.below - 0.1], [right, top + 0.1]);
      else if (accent === 'hut')
        stroke([middleX - half, top + 0.06], [middleX, top - 0.14], [middleX + half, top + 0.06]);
      else if (accent === 'pfeil')
        stroke(
          [left, top - 0.06],
          [right + 0.06, top - 0.07],
          [right - 0.1, top - 0.18],
          [right + 0.06, top - 0.07],
          [right - 0.1, top + 0.04],
        );
      else if (accent === 'tilde')
        stroke(
          [middleX - half, top],
          [middleX - half / 2, top - 0.1],
          [middleX, top - 0.04],
          [middleX + half / 2, top + 0.02],
          [middleX + half, top - 0.08],
        );
      else if (accent === 'punkt' || accent === 'punkte')
        for (const offset of accent === 'punkt' ? [0] : [-0.13, 0.13])
          stroke([middleX + offset - 0.02, top - 0.06], [middleX + offset + 0.02, top - 0.06]);
      else if (accent === 'klammer_oben') {
        const edge = -body.above;
        stroke(
          [left, edge],
          [left + 0.1, edge - 0.12],
          [middleX - 0.15, edge - 0.12],
          [middleX, edge - 0.28],
          [middleX + 0.15, edge - 0.12],
          [right - 0.1, edge - 0.12],
          [right, edge],
        );
        extend(-edge + 0.3, 0);
      } else if (accent === 'klammer') {
        const edge = body.below;
        stroke(
          [left, edge],
          [left + 0.1, edge + 0.12],
          [middleX - 0.15, edge + 0.12],
          [middleX, edge + 0.28],
          [middleX + 0.15, edge + 0.12],
          [right - 0.1, edge + 0.12],
          [right, edge],
        );
        extend(0, edge + 0.3);
      }
      extend(-top + 0.2, 0);
      result.width += body.width + 0.1;
    } else if (kind === 'grenzen') {
      const [, baseTree, upperTree, lowerTree, scale] = node,
        base = layOut(baseTree),
        upper = upperTree.length ? layOut(upperTree) : null,
        lower = lowerTree.length ? layOut(lowerTree) : null,
        width = Math.max(
          base.width * scale,
          (upper ? upper.width : 0) * 0.6,
          (lower ? lower.width : 0) * 0.6,
        ),
        middleX = result.width + 0.06 + width / 2,
        extent = scale > 1 ? [0.85, 0.85] : [base.above, base.below];
      place(base, middleX - (base.width * scale) / 2, 0, scale);
      if (scale > 1) extend(...extent);
      if (lower)
        place(
          lower,
          middleX - lower.width * 0.3,
          extent[1] + lower.above * 0.6 - (scale > 1 ? 0 : 0.02),
          0.6,
        );
      if (upper) place(upper, middleX - upper.width * 0.3, -extent[0] - upper.below * 0.6, 0.6);
      result.width += width + 0.22;
    } else if (kind === 'klammer' || kind === 'gitter') {
      let inner;
      if (kind === 'klammer') inner = layOut(node[3]);
      else {
        // Cells: columns as wide as necessary, rows as high as necessary.
        const cells = node[4].map(row => row.map(layOut)),
          columns = Math.max(...cells.map(row => row.length)),
          isRightLeft = node[3] === 'rl',
          widths = [...Array(columns).keys()].map(column =>
            Math.max(...cells.map(row => (row[column] ? row[column].width : 0))),
          ),
          heights = cells.map(row => [
            Math.max(...row.map(cell => cell.above)),
            Math.max(...row.map(cell => cell.below)),
          ]),
          total = heights.reduce((sum, row) => sum + row[0] + row[1] + 0.22, -0.22);
        inner = {
          width:
            widths.reduce((body, b) => body + b, 0) + (columns - 1) * (isRightLeft ? 0.22 : 0.85),
          above: total / 2,
          below: total / 2,
          strokes: [],
        };
        let y = -total / 2;
        cells.forEach((row, rowIndex) => {
          y += heights[rowIndex][0];
          let x = 0;
          row.forEach((cell, column) => {
            const dx =
              node[3] === 'l'
                ? 0
                : isRightLeft
                  ? column % 2
                    ? 0
                    : widths[column] - cell.width
                  : (widths[column] - cell.width) / 2;
            for (const stroke of cell.strokes)
              inner.strokes.push(
                stroke.points
                  ? { points: stroke.points.map(([body, b]) => [x + dx + body, y + b]) }
                  : { ...stroke, x: x + dx + stroke.x, y: y + stroke.y },
              );
            x += widths[column] + (isRightLeft ? 0.22 : 0.85);
          });
          y += heights[rowIndex][1] + 0.22;
        });
      }
      const leftSign = node[1].trim(),
        rightSign = node[2].trim(),
        top = -inner.above - 0.02,
        bottom = inner.below + 0.02;
      result.width += 0.06;
      if (leftSign) {
        const [strokes, width] = bracketStrokes(leftSign, result.width, top, bottom, 1);
        strokes.forEach(points => stroke(...points));
        result.width += width + 0.12;
      }
      place(inner, result.width, 0, 1);
      result.width += inner.width;
      if (rightSign) {
        const [strokes, width] = bracketStrokes(rightSign, result.width + 0.12, top, bottom, -1);
        strokes.forEach(points => stroke(...points));
        result.width += width + 0.18;
      } else result.width += 0.06;
      if (rightSign || leftSign)
        corner = { top: -top - 0.35, bottom: bottom - 0.35, at: result.width };
    }
  }
  return result;
}

// Where a leader line may point to: the middle of a line, not its ends. Nothing would be left of a
// tiny stroke, then it points to its middle.
const middlePart = (points, middle) => {
  const inner = points.filter((_, i) => i >= points.length * 0.15 && i <= points.length * 0.85);
  return inner.length ? inner : [middle];
};
// The words of a sketch, last and all together: each goes where no line and no other word is. If it
// is too narrow at its part, it moves away and points to the part with a leader line, as in a
// technical drawing.
async function labelParts(words, ink, areas, area, bodyTop, em, isInstant) {
  em = Math.max(em * clamp(1.3 - 0.045 * words.length, 0.72, 1), Math.min(em, 12 * screenScale()));
  const collides = (a, b, gap = 0) =>
    Math.abs(a.x - b.x) < (a.width + b.width) / 2 + 3 + gap &&
    Math.abs(a.y - b.y) < (a.height + b.height) / 2 + gap / 2;
  const crosses = (from, to, word) => {
    const steps = Math.ceil(Math.hypot(to[0] - from[0], to[1] - from[1]) / 6);
    for (let i = 1; i < steps; i++)
      if (
        Math.abs(from[0] + ((to[0] - from[0]) * i) / steps - word.x) < word.width / 2 + 3 &&
        Math.abs(from[1] + ((to[1] - from[1]) * i) / steps - word.y) < word.height / 2
      )
        return true;
    return false;
  };
  const sideOf = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]),
    intersect = (a, b, c, d) =>
      sideOf(a, b, c) * sideOf(a, b, d) < 0 && sideOf(c, d, a) * sideOf(c, d, b) < 0;
  for (const word of words) {
    word.element = addText(word.group, word.part.text, 'bunt hof fest');
    const fullWidth = textWidth(word.element) * em,
      box = word.box;
    // A word belongs into its box: rather smaller inside than large next to it (there it would be
    // taken for the neighbour's word). If something is in a part already (the nucleus in the cell),
    // its name does not belong into the middle: it would seem to mean what lies there.
    const isOccupied =
      word.contains &&
      (ink.some((point, i) => (i < word.inkFrom || i >= word.inkTo) && word.contains(point)) ||
        words.some(other => other.isFree && word.contains(other.spots[0])));
    if (isOccupied) {
      if (!box) word.spots = word.spots.slice(1);
      word.anchors = box ? ink.slice(word.inkFrom, word.inkTo) : word.anchors.slice(1);
    }
    const fit = box
      ? Math.min(1, word.innerWidth / fullWidth, (0.86 * (box.bottom - box.top)) / (1.15 * em))
      : 1;
    word.scale = box && fit < 1 && fit * em >= Math.max(12 * screenScale(), 0.4 * em) ? fit : 1;
    const isInside = box && (word.scale < 1 || fit === 1),
      width = (word.width = fullWidth * word.scale),
      height = (word.height = 1.15 * em * word.scale);
    word.candidates = word.isFree
      ? [
          [0, 0, 0],
          [0, -1, 0.5],
          [0, 1, 0.5],
          [0.6, 0, 1],
          [-0.6, 0, 1],
        ].map(([dx, dy, penalty]) => [
          word.spots[0][0] + dx * width,
          word.spots[0][1] + dy * height,
          penalty,
        ])
      : [
          ...(box
            ? isInside
              ? [
                  ...(isOccupied ? [] : [[...word.center, -3]]),
                  ...(box.isRectangle
                    ? [
                        [box.left + width / 2 + 0.4 * em, box.top + 0.72 * height, -2],
                        [word.center[0], box.top + 0.72 * height, -1.9],
                        [box.right - width / 2 - 0.4 * em, box.top + 0.72 * height, -1.8],
                        [box.left + width / 2 + 0.4 * em, box.bottom - 0.72 * height, -1.7],
                        [word.center[0], box.bottom - 0.72 * height, -1.6],
                        [box.left + width / 2 + 0.4 * em, word.center[1], -1.5],
                        [box.right - width / 2 - 0.4 * em, word.center[1], -1.4],
                      ]
                    : []),
                ]
              : []
            : width < word.innerWidth && !isOccupied
              ? [[...word.center, -3]]
              : []),
          ...word.spots.flatMap((spot, rank) =>
            [
              [0, -1],
              [0, 1],
              [1, 0],
              [-1, 0],
              [0.8, -0.9],
              [-0.8, -0.9],
              [0.8, 0.9],
              [-0.8, 0.9],
            ].flatMap(([dx, dy]) =>
              [1, 1.7].map(gap => [
                spot[0] + dx * (width / 2 + 0.5 * em * gap),
                spot[1] + dy * height * 0.85 * gap,
                rank * 0.6 + gap,
              ]),
            ),
          ),
        ];
  }
  const findSpot = (word, others, isWide) => {
    let best = null;
    const { width, height, box } = word;
    const check = (wantedX, wantedY, penalty, hasLeader) => {
      const spot = {
        x: clamp(wantedX, area.left + width / 2 + 2, area.right - width / 2 - 2),
        y: clamp(wantedY, bodyTop + height / 2, area.bottom - height / 2),
        width,
        height,
      };
      let cost = penalty + Math.hypot(spot.x - wantedX, spot.y - wantedY) / em;
      if (hasLeader) {
        const [toX, toY] = word.anchors.reduce((nearest, anchor) =>
            Math.hypot(anchor[0] - spot.x, anchor[1] - spot.y) <
            Math.hypot(nearest[0] - spot.x, nearest[1] - spot.y)
              ? anchor
              : nearest,
          ),
          dx = toX - spot.x,
          dy = toY - spot.y;
        const from =
            Math.abs(dy) > height / 2 + 0.25 * em && Math.abs(dx) < width / 2 + em
              ? [
                  spot.x + clamp(dx, -width * 0.4, width * 0.4),
                  spot.y + Math.sign(dy) * (height / 2 + 1),
                ]
              : [spot.x + Math.sign(dx) * (width / 2 + 0.22 * em), spot.y],
          length = Math.hypot(toX - from[0], toY - from[1]);
        if (length < 0.5 * em || (Math.abs(dx) < width / 2 && Math.abs(dy) < height / 2)) return;
        spot.leader = [from, [toX, toY]];
        cost += 2 + (0.28 * length) / em;
      }
      const bestSoFar = best ? best.cost : Infinity;
      let crowding = 0;
      // cost only grows: whoever is worse already is not computed to the end
      const bump = amount => {
        cost += amount;
        crowding += amount;
      };
      for (const other of others) {
        if (cost >= bestSoFar) return;
        if (collides(other, spot)) bump(30);
        else if (Math.abs(other.y - spot.y) < 0.5 * height && collides(other, spot, 0.7 * em))
          cost += 3;
      }
      for (const other of others) {
        if (cost >= bestSoFar) return;
        if (other.leader) {
          if (spot.leader && intersect(...spot.leader, ...other.leader)) bump(14);
          if (crosses(...other.leader, spot)) bump(14);
        }
        if (spot.leader && crosses(...spot.leader, other)) bump(25);
      }
      if (cost >= bestSoFar) return;
      for (const [inkX, inkY] of ink)
        if (
          Math.abs(inkX - spot.x) < width / 2 + (box ? 1 : 3) &&
          Math.abs(inkY - spot.y) < height * 0.52
        ) {
          bump(1.6);
          if (cost >= bestSoFar) return;
        }
      if (!word.isFree)
        for (const area of areas)
          if (
            area !== box &&
            !(
              box &&
              area.left <= box.left + 2 &&
              area.top <= box.top + 2 &&
              area.right >= box.right - 2 &&
              area.bottom >= box.bottom - 2
            ) &&
            spot.x + width / 2 > area.left &&
            spot.x - width / 2 < area.right &&
            spot.y + height / 2 > area.top &&
            spot.y - height / 2 < area.bottom
          )
            cost += 9;
      if (!best || cost < best.cost) best = { ...spot, cost, crowding };
    };
    for (const [x, y, penalty] of word.candidates) check(x, y, penalty);
    if (isWide && best.crowding > 3)
      for (let y = bodyTop + height / 2; y <= area.bottom - height / 2 + 1; y += height * 0.8)
        for (let i = 0; i <= 16; i++)
          check(
            area.left + width / 2 + 2 + ((area.right - area.left - width - 4) * i) / 16,
            y,
            0,
            true,
          );
    return best;
  };
  const placed = [];
  for (const word of words) placed.push((word.spot = findSpot(word, placed)));
  // while it searches, the whole stage stands still: with very dense sketches rather a little
  // tighter than longer
  const deadline = performance.now() + 500;
  for (
    let round = 0;
    round < 4 && words.some(word => word.spot.crowding > 3);
    round++ // the most crowded first: whoever moves aside makes room for the others
  )
    for (const word of [...words].sort((a, b) => b.spot.cost - a.spot.cost))
      if (performance.now() < deadline)
        word.spot = findSpot(
          word,
          words.filter(other => other !== word).map(other => other.spot),
          true,
        );
  for (const word of words) {
    const { x, y, leader } = word.spot;
    if (leader) {
      const [from, to] = leader;
      await drawStroke(
        word.group,
        `M${from[0].toFixed(1)},${from[1].toFixed(1)}L${to[0].toFixed(1)},${to[1].toFixed(1)}`,
        isInstant,
        70,
        'bezug',
      );
      addSvg(
        'circle',
        { class: 'ziel', cx: to[0], cy: to[1], r: Math.max(3.4, 0.17 * em) },
        word.group,
      );
      word.group.append(word.element);
    }
    positionText(word.element, x, y, em * word.scale, 'middle', area.right - area.left);
    await writeText(word.element, isInstant, writingTime(word.part.text.length, 9, 60, 170));
  }
}

// If hervor names nodes of a net that a path connects, that is the path that matters: their ids in
// order, otherwise nothing.
function mainPath(form) {
  const named = form.hervor || [],
    ids = form.kaesten.map(node => node.id);
  return !isClassic() &&
    named.length > 1 &&
    named
      .slice(1)
      .every((id, i) =>
        form.wege.some(
          way =>
            (ids[way.von] === named[i] && ids[way.nach] === id) ||
            (ids[way.nach] === named[i] && ids[way.von] === id),
        ),
      )
    ? named
    : [];
}
// A takeaway sentence as plain text, a key number large with its explanation next to it
// (einteilung.ruhig).
async function drawTakeaway(group, form, isInstant) {
  const box = formBox(form),
    em = form.gr
      ? form.gr / devicePixelRatio
      : Math.min((box.right - box.left) / form.m[0], (box.bottom - box.top) / form.m[1]),
    colorClass = form.farbe === 'rot' ? 'bunt' : '';
  group.spots = {};
  if (form.schlicht === 'zahl') {
    const [number, ...explanation] = form.zeilen,
      label = addText(group, number, 'zahl ' + colorClass),
      width = textWidth(label),
      gap = explanation.length ? 0.75 * em : 0,
      smallLabels = explanation.map(line => addText(group, line, 'klein')),
      smallWidth = Math.max(0, ...smallLabels.map(textWidth)) * 0.9 * em;
    const numberEm = Math.min(
        3 * em,
        (box.right - box.left - gap - smallWidth) / Math.max(width, 0.1),
        (box.bottom - box.top) / 1.02,
      ),
      middleY = box.bottom - numberEm * 0.5,
      baseline = middleY + numberEm * 0.34;
    positionText(label, box.left - 0.03 * numberEm, middleY, numberEm, 'start');
    await writeText(label, isInstant, writingTime(number.length, 40, 120, 320));
    for (const [i, small] of smallLabels.entries()) {
      positionText(
        small,
        box.left + width * numberEm + gap,
        baseline - 0.306 * em - (smallLabels.length - 1 - i) * 1.2 * em,
        0.9 * em,
        'start',
      );
      await writeText(small, isInstant, writingTime(explanation[i].length, 9, 60, 200));
    }
    return;
  }
  const labels = form.zeilen.map(line => addText(group, line, form.haupt ? 'titel' : colorClass)),
    lineEm = Math.min(
      em,
      (1.03 * (box.right - box.left)) / Math.max(...labels.map(textWidth), 0.1),
    ),
    lineHeight = (form.m[1] * em) / form.zeilen.length;
  for (const [i, label] of labels.entries()) {
    positionText(label, box.left, box.top + (i + 0.5) * lineHeight, lineEm, 'start');
    await writeText(label, isInstant, writingTime(form.zeilen[i].length, 9, 80, 280));
  }
}

// A table on a narrow board: every row becomes a block, the headers on the left, the values on the
// right.
async function drawTableAsBlocks(group, form, isInstant) {
  const area = fitForm(form, group),
    em = area.em,
    block = form.block,
    valueX = area.x + (0.25 + block.links) * em;
  let y = await drawHeading(group, form, area, isInstant);
  group.spots.z1 = [];
  for (let column = 1; column < block.kopf.length; column++) group.spots[`s${column + 1}`] = [];
  for (const [i, row] of block.werte.entries()) {
    const heights = block.hoehen[i],
      blockTop = y,
      names = row[0].map((line, index) => {
        const label = addText(group, line, 'fest');
        positionText(
          label,
          area.x,
          y + (0.65 + 1.25 * index) * em,
          em * 1.02,
          'start',
          area.width - 0.4 * em,
        );
        return label;
      });
    rememberSpot(group, `${i + 2},1`, area.x, y, area.x + area.width, y + heights[0] * em);
    if (names.length)
      await writeTexts(names, isInstant, writingTime(row[0].join('').length, 8, 80, 200));
    y += heights[0] * em;
    for (let column = 1; column < block.kopf.length; column++) {
      const labels = [
        ...block.kopf[column].map((line, index) => {
          const label = addText(group, line, 'klein');
          positionText(
            label,
            area.x,
            y + (0.61 + 1.1 * index) * em,
            em * 0.88,
            'start',
            (block.links - 0.2) * em,
          );
          return label;
        }),
        ...row[column].map((line, index) => {
          const label = addText(group, line);
          positionText(
            label,
            valueX,
            y + (0.61 + 1.22 * index) * em,
            em,
            'start',
            area.x + area.width - valueX,
          );
          return label;
        }),
      ];
      const spot = {
        left: valueX - 0.3 * em,
        top: y,
        right: area.x + area.width,
        bottom: y + heights[column] * em,
      };
      group.spots[`${i + 2},${column + 1}`] = spot;
      group.spots[`s${column + 1}`].push(spot);
      if (labels.length)
        await writeTexts(labels, isInstant, writingTime(labels.length, 60, 80, 220));
      y += heights[column] * em;
    }
    rememberSpot(group, `z${i + 2}`, area.x, blockTop, area.x + area.width, y);
    y += 0.375 * em;
    if (i < block.werte.length - 1)
      addSvg(
        'path',
        { class: 'haar', d: `M${area.x + 0.2 * em},${y}H${area.x + area.width - 0.2 * em}` },
        group,
      );
    y += 0.375 * em;
  }
}
async function drawTimelineDown(group, form, isInstant) {
  // A timeline on a narrow board: it runs downwards, the text stands to the right of it. On a wide
  // one in two columns.
  const area = fitForm(form, group, 38),
    em = area.em,
    bodyTop = await drawHeading(group, form, area, isInstant),
    columnCount = form.spalten || 1,
    perColumn = Math.ceil(form.werte.length / columnCount),
    heightOf = entry => (2.05 + 1.22 * entry.zeilen.length) * em,
    columnWidth = (area.width - (columnCount - 1) * 2 * em) / columnCount;
  const columns = [...Array(columnCount).keys()].map(i =>
      form.werte.slice(i * perColumn, (i + 1) * perColumn),
    ),
    extraGap = clamp(
      Math.min(
        ...columns.map(
          entries =>
            (area.y +
              area.height -
              bodyTop -
              entries.reduce((sum, entry) => sum + heightOf(entry), 0)) /
            Math.max(entries.length - 1, 1),
        ),
      ),
      0,
      1.4 * em,
    );
  for (const [column, entries] of columns.entries()) {
    const x = area.x + 0.36 * em + column * (columnWidth + 2 * em),
      maxWidth = columnWidth - 1.5 * em;
    let y = bodyTop;
    await drawStroke(
      group,
      `M${x},${y + 0.7 * em}V${y + entries.reduce((sum, entry) => sum + heightOf(entry), 0) + extraGap * (entries.length - 1) - heightOf(entries.at(-1)) + (column < columnCount - 1 ? heightOf(entries.at(-1)) - 0.5 * em : 0.7 * em)}`,
      isInstant,
      260,
    );
    for (const [i, entry] of entries.entries()) {
      const entryGroup = addSvg('g', { class: 'f-' + (entry.farbe || 'mint') }, group),
        middleY = y + 0.7 * em,
        labels = [];
      dotOnLine(entryGroup, x, middleY, 0.33 * em);
      leadPen(x, middleY, isInstant);
      const label = addText(
        entryGroup,
        (entry.symbol ? entry.symbol + ' ' : '') + entry.name,
        'fest',
      );
      positionText(label, x + 1.1 * em, middleY, em * 1.05, 'start', maxWidth);
      labels.push(label);
      entry.zeilen.forEach((line, index) => {
        const label = addText(group, line, 'leiser');
        positionText(
          label,
          x + 1.1 * em,
          y + (1.35 + (index + 0.5) * 1.22) * em,
          em * 0.95,
          'start',
          maxWidth,
        );
        labels.push(label);
      });
      rememberSpot(
        group,
        `z${column * perColumn + i + 1}`,
        x - 0.6 * em,
        y - 0.15 * em,
        x + columnWidth - 0.1 * em,
        y + heightOf(entry) - 0.55 * em,
      );
      for (const label of labels)
        await writeText(label, isInstant, writingTime(label.textContent.length, 9, 60, 170));
      y += heightOf(entry) + extraGap;
    }
  }
}
// Details that are only on a large board (einteilung._mit_notizen): small and pale, next to their
// place or below it.
async function drawNotes(group, form, isInstant) {
  const notes = form.notizen,
    em = notes.em,
    core = notes.core,
    noteGroup = addSvg('g', { class: 'notizen' }, group),
    lineHeight = 1.24 * notes.s * em;
  if (!reducedMotion && !isInstant()) noteGroup.animate([{ opacity: 0 }, {}], { duration: 420 });
  const writeLine = (text, x, y, className, maxWidth) => {
    const label = addText(noteGroup, text, className);
    positionText(label, x, y, notes.s * em, 'start', maxWidth);
    label.style.clipPath = 'none';
  };
  if (notes.wo === 'neben') {
    const x = core.right + 1.9 * em,
      spots = notes.n
        .map(note => {
          const spot = [group.spots && group.spots[note.an]].flat()[0],
            height = note.zeilen.length * lineHeight;
          return { note, height, middleY: spot ? (spot.top + spot.bottom) / 2 : null, spot };
        })
        .sort((a, b) => (a.middleY ?? 1e9) - (b.middleY ?? 1e9));
    let nextFree = notes.top;
    for (const entry of spots) {
      entry.y = Math.max(
        entry.middleY === null ? nextFree : entry.middleY - entry.height / 2,
        nextFree,
      );
      nextFree = entry.y + entry.height + 0.5 * em;
    }
    let overflow = nextFree - 0.5 * em - notes.bottom;
    for (const entry of [...spots].reverse()) {
      if (overflow <= 0) break;
      entry.y -= overflow;
      const previous = spots[spots.indexOf(entry) - 1];
      overflow = previous ? previous.y + previous.height + 0.5 * em - entry.y : 0;
    }
    for (const entry of spots) {
      if (entry.middleY !== null)
        addSvg(
          'path',
          {
            class: 'haar kraeftig',
            d: `M${core.right + 0.5 * em},${entry.middleY}C${core.right + 1.1 * em},${entry.middleY} ${core.right + 1 * em},${entry.y + entry.height / 2} ${core.right + 1.6 * em},${entry.y + entry.height / 2}`,
          },
          noteGroup,
        );
      entry.note.zeilen.forEach((line, i) =>
        writeLine(line, x, entry.y + (i + 0.5) * lineHeight, 'klein'),
      );
    }
    return;
  }
  const columnWidth = (notes.right - notes.left) / notes.spalten,
    anchors =
      form.form === 'graph' && notes.n.length <= notes.spalten && group.spots
        ? notes.n.map(note => [group.spots[note.an]].flat()[0])
        : [];
  let y = core.bottom + 0.7 * em;
  if (anchors.length > 0 && anchors.every(Boolean)) {
    // they hang below their point, where its value is on the axis as well
    const entries = notes.n
      .map((note, i) => ({
        note,
        middle: (anchors[i].left + anchors[i].right) / 2,
        labels: note.zeilen.map((line, lineIndex) =>
          addText(noteGroup, line, lineIndex < (note.kopf || 0) ? 'fest' : 'klein'),
        ),
      }))
      .sort((a, b) => a.middle - b.middle);
    let nextFree = notes.left;
    for (const entry of entries) {
      entry.width = Math.max(...entry.labels.map(textWidth)) * notes.s * em;
      entry.x = Math.max(entry.middle - entry.width / 2, nextFree);
      nextFree = entry.x + entry.width + 1.2 * notes.s * em;
    }
    let rightLimit = notes.right;
    for (const entry of [...entries].reverse()) {
      entry.x = Math.max(Math.min(entry.x, rightLimit - entry.width), notes.left);
      rightLimit = entry.x - 1.2 * notes.s * em;
    }
    for (const entry of entries)
      entry.labels.forEach((label, lineIndex) => {
        positionText(label, entry.x, y + (lineIndex + 0.5) * lineHeight, notes.s * em, 'start');
        label.style.clipPath = 'none';
      });
    return;
  }
  for (let i = 0; i < notes.n.length; i += notes.spalten) {
    const row = notes.n.slice(i, i + notes.spalten);
    row.forEach((note, column) =>
      note.zeilen.forEach((line, lineIndex) =>
        writeLine(
          line,
          notes.left + column * columnWidth + 0.1 * em,
          y + (lineIndex + 0.5) * lineHeight,
          lineIndex < (note.kopf || 0) ? 'fest' : 'klein',
          columnWidth - 0.8 * em,
        ),
      ),
    );
    y += Math.max(...row.map(note => note.zeilen.length)) * lineHeight + 0.6 * em;
  }
}
// Where the form stands in a box and where its details, in page pixels: [form without details,
// details].
function splitNotes(form) {
  const notes = form.notizen;
  if (!notes) return [form, null];
  const ratio = devicePixelRatio,
    box = formBox(form),
    em = form.gr
      ? form.gr / ratio
      : Math.min((box.right - box.left) / form.m[0], (box.bottom - box.top) / form.m[1]);
  if (form.dehnt && form.gr) {
    // with the details, too, it fills its whole box
    const noteSpace = (notes.platz || 0) * em,
      right = notes.wo === 'neben' ? box.right - noteSpace : box.right,
      bottom = notes.wo === 'neben' ? box.bottom : box.bottom - noteSpace;
    return [
      {
        ...form,
        notizen: null,
        m: [notes.b, notes.h],
        x: Math.min(form.x, form.x2),
        y: Math.min(form.y, form.y2),
        x2: right * ratio + currentScreen.links,
        y2: bottom * ratio + currentScreen.oben,
      },
      { ...form, notizen: { ...notes, em, core: { ...box, right, bottom }, ...box } },
    ];
  }
  const left = form.links ? box.left : (box.left + box.right) / 2 - (form.m[0] * em) / 2,
    top = form.links ? box.top : (box.top + box.bottom) / 2 - (form.m[1] * em) / 2;
  const x = notes.wo === 'neben' || form.links ? left : left + ((form.m[0] - notes.b) * em) / 2,
    y = notes.wo === 'neben' && !form.links ? top + ((form.m[1] - notes.h) * em) / 2 : top,
    core = { left: x, top: y, right: x + notes.b * em, bottom: y + notes.h * em },
    toReal = (value, offset) => value * ratio + offset;
  return [
    {
      ...form,
      notizen: null,
      m: [notes.b, notes.h],
      x: toReal(core.left, currentScreen.links),
      y: toReal(core.top, currentScreen.oben),
      x2: toReal(core.right, currentScreen.links),
      y2: toReal(core.bottom, currentScreen.oben),
    },
    {
      ...form,
      notizen: {
        ...notes,
        em,
        core,
        left,
        top,
        right: left + form.m[0] * em,
        bottom: top + form.m[1] * em,
      },
    },
  ];
}
async function drawForm(group, form, isInstant) {
  // One form into its box, with details. group.form: so it can stand differently on the same board
  // (layout).
  group.form = form;
  const [core, withNotes] = splitNotes(form);
  await BOARD_FORMS[form.form](group, core, isInstant);
  if (
    form.hervor &&
    !(form.form === 'netz' && mainPath(form).length) &&
    form.hervor.length &&
    !form.zoom
  )
    await highlight(group, form.hervor, isInstant); // from close up it is highlighted already
  if (withNotes) await drawNotes(group, withNotes, isInstant);
}

const BOARD_FORMS = {
  async tafel(group, form, isInstant) {
    if (!form.text) return;
    if (form.titel) {
      // board_arrangement.py: in which lines, where and how large
      const box = formBox(form),
        ratio = devicePixelRatio,
        em = form.titel.gr / ratio;
      for (const [i, line] of form.titel.z.entries()) {
        const label = addText(group, line, 'titel');
        positionText(
          label,
          box.left + form.titel.x / ratio,
          box.top + form.titel.y / ratio + (i + 0.62) * 1.24 * em,
          em,
          'start',
          form.titel.b / ratio,
        );
        await writeText(label, isInstant, writingTime(line.length, 13, 90, 300));
        if (isClassic() && i === form.titel.z.length - 1) {
          const width = label.getComputedTextLength(),
            x = box.left + form.titel.x / ratio,
            y = box.top + form.titel.y / ratio + (i + 1.12) * 1.24 * em;
          await drawStroke(
            group,
            `M${x},${y}Q${x + width / 2},${y - 3} ${x + width},${y - 1}`,
            isInstant,
            130,
            'strich',
          );
        }
      }
      return;
    }
    const box = formBox(form),
      label = addText(group, form.text, 'titel'),
      scale = clamp((form.kopf || 72) / devicePixelRatio / 72, 0.7, 2);
    if (!isClassic()) {
      positionText(
        label,
        box.left + 26 * scale,
        box.top + 36 * scale,
        27 * scale,
        'start',
        box.right - box.left - 120 * scale,
      );
      await writeText(label, isInstant, writingTime(form.text.length, 13, 140, 380));
      return;
    }
    positionText(
      label,
      box.left + 24 * scale,
      box.top + 29 * scale,
      30 * scale,
      'start',
      box.right - box.left - 120 * scale,
    );
    await writeText(label, isInstant, writingTime(form.text.length, 13, 140, 380));
    const width = label.getComputedTextLength();
    await drawStroke(
      group,
      `M${box.left + 23 * scale},${box.top + 52 * scale}Q${box.left + 24 * scale + width / 2},${box.top + 48 * scale} ${box.left + 30 * scale + width},${box.top + 50 * scale}`,
      isInstant,
      130,
      'strich',
    );
  },
  async formel(group, form, isInstant) {
    const box = formBox(form),
      tree = highlightExponent(form.baum),
      layOutAt = em => {
        const meter = textMeter(group, em),
          formula = layoutFormula(tree, meter);
        meter.dispose();
        return formula;
      },
      fitEm = formula =>
        clamp(
          Math.min(
            (box.right - box.left) / formula.width,
            (box.bottom - box.top) / (formula.above + formula.below),
          ),
          8,
          form.gr ? (1.1 * form.gr) / devicePixelRatio : form.frei ? 400 : 56 * screenScale(),
        );
    group.spots = {};
    let formula = layOutAt(40),
      em = fitEm(formula);
    // at small sizes the font has wider characters
    if (em < 34) {
      formula = layOutAt(em);
      em = fitEm(formula);
    }
    const x = form.links ? box.left : (box.left + box.right) / 2 - (formula.width * em) / 2,
      y = centerY(form, box) + ((formula.above - formula.below) * em) / 2;
    const msPerEm = writingTime(formula.width, 62, 160, 1100) / Math.max(formula.width, 1),
      toPoint = ([emX, emY]) => [x + emX * em, y + emY * em];
    for (const stroke of formula.strokes) {
      // In the order in which one would write it by hand.
      if (stroke.points) {
        const points = stroke.points.map(toPoint);
        await drawStroke(
          group,
          points.length > 6
            ? smoothOpen(points)
            : 'M' + points.map(point => point.map(value => value.toFixed(1)).join(',')).join('L'),
          isInstant,
          70,
          'fein',
        );
        continue;
      }
      if (!stroke.text.trim()) continue;
      const label = addText(group, '', stroke.isMint ? 't-mint' : 'bunt');
      label.textContent = stroke.text;
      positionText(label, x + stroke.x * em, y + stroke.y * em, stroke.scale * em, 'start');
      await writeText(
        label,
        isInstant,
        Math.max(stroke.text.length * 0.5 * stroke.scale * msPerEm, 18),
      );
    }
  },
  async kasten(group, form, isInstant) {
    if (form.schlicht) return drawTakeaway(group, form, isInstant);
    const area = fitForm(form, group, 34);
    await drawFrame(group, area.left, area.top, area.right, area.bottom, area.em, isInstant, 220);
    await drawContent(
      group,
      form,
      area.left,
      area.top,
      area.right,
      area.bottom,
      area.em,
      isInstant,
    );
  },
  async matrix(group, form, isInstant) {
    const box = formBox(form),
      rows = form.zeilen,
      rowCount = rows.length,
      columnCount = rows[0].length;
    group.spots = {};
    const name = form.text ? addText(group, form.text, 'bunt') : null,
      cells = rows.map(row => row.map(value => addText(group, value)));
    const columnWidths = [...Array(columnCount).keys()].map(column =>
        Math.max(0.55, ...cells.map(row => textWidth(row[column]))),
      ),
      gap = 0.95,
      padding = 0.62,
      nameWidth = name ? textWidth(name) + 0.4 : 0;
    const totalWidth =
        nameWidth +
        2 * padding +
        columnWidths.reduce((sum, width) => sum + width, 0) +
        gap * (columnCount - 1),
      totalHeight = rowCount * 1.5 + 0.25;
    const em = clamp(
        Math.min((box.right - box.left) / totalWidth, (box.bottom - box.top) / totalHeight),
        8,
        form.gr ? (1.1 * form.gr) / devicePixelRatio : form.frei ? 400 : 44 * screenScale(),
      ),
      middleX = form.links ? box.left + (totalWidth * em) / 2 : (box.left + box.right) / 2,
      middleY = centerY(form, box);
    const left = middleX - (totalWidth * em) / 2 + nameWidth * em,
      right = middleX + (totalWidth * em) / 2,
      top = middleY - (totalHeight * em) / 2,
      bottom = middleY + (totalHeight * em) / 2,
      hook = 0.26 * em;
    let x = left + padding * em;
    const xs = columnWidths.map(width => {
        const center = x + (width * em) / 2;
        x += (width + gap) * em;
        return center;
      }),
      rowY = i => middleY + (i - (rowCount - 1) / 2) * 1.5 * em;
    const spotOf = (rowFrom, rowTo, columnFrom, columnTo) => [
      xs[columnFrom] - (columnWidths[columnFrom] * em) / 2 - 0.28 * em,
      rowY(rowFrom) - 0.66 * em,
      xs[columnTo] + (columnWidths[columnTo] * em) / 2 + 0.28 * em,
      rowY(rowTo) + 0.66 * em,
    ];
    for (let i = 0; i < rowCount; i++) {
      rememberSpot(group, `z${i + 1}`, ...spotOf(i, i, 0, columnCount - 1));
      for (let column = 0; column < columnCount; column++) {
        rememberSpot(group, `s${column + 1}`, ...spotOf(0, rowCount - 1, column, column));
        rememberSpot(group, `${i + 1},${column + 1}`, ...spotOf(i, i, column, column));
      }
    }
    group.spots.diag = [...Array(Math.min(rowCount, columnCount)).keys()].map(
      i => group.spots[`${i + 1},${i + 1}`],
    );
    if (name) {
      positionText(name, left - 0.4 * em, middleY, em, 'end');
      await writeText(name, isInstant, 110);
    }
    await drawStroke(
      group,
      `M${left + hook},${top}L${left + 1},${top + 1}L${left},${bottom - 1}L${left + hook + 1},${bottom}`,
      isInstant,
      110,
      'fein',
    );
    for (const [i, row] of cells.entries()) {
      row.forEach((label, column) => positionText(label, xs[column], rowY(i), em));
      await writeTexts(row, isInstant, writingTime(columnCount, 48, 80, 190));
    }
    await drawStroke(
      group,
      `M${right - hook},${top}L${right - 1},${top + 1}L${right},${bottom - 1}L${right - hook - 1},${bottom}`,
      isInstant,
      110,
      'fein',
    );
    const divider = form.trennung;
    if (divider > 0 && divider < columnCount) {
      const dividerX =
        (xs[divider - 1] +
          (columnWidths[divider - 1] * em) / 2 +
          xs[divider] -
          (columnWidths[divider] * em) / 2) /
        2;
      await drawStroke(
        group,
        `M${dividerX},${top + 3}L${dividerX + 1},${bottom - 3}`,
        isInstant,
        120,
        'duenn',
      );
    }
  },
  async tabelle(group, form, isInstant) {
    if (form.block) return drawTableAsBlocks(group, form, isInstant);
    const area = fitForm(form, group),
      em = area.em,
      stretch = Math.max(
        area.width / (form.spalten.reduce((sum, size) => sum + size, 0) * em),
        0.1,
      ),
      xs = [area.x];
    for (const size of form.spalten) xs.push(xs.at(-1) + size * em * stretch);
    let y = await drawHeading(group, form, area, isInstant);
    const bodyTop = y,
      rowStretch = Math.max(
        (area.y + area.height - y) / (form.hoehen.reduce((sum, size) => sum + size, 0) * em),
        0.1,
      ),
      // hasOwnHeader: the columns are the things, the rows their properties
      hasOwnHeader = !form.zeilen[0][0].join('').trim();
    for (const [i, row] of form.zeilen.entries()) {
      const height = form.hoehen[i] * em * rowStretch,
        labels = [];
      row.forEach((lines, column) => {
        const isHeader = i === 0,
          isThing = isHeader ? hasOwnHeader : !hasOwnHeader && column === 0,
          isSubdued = isHeader ? !hasOwnHeader : hasOwnHeader && column === 0;
        lines.forEach((line, index) => {
          const label = addText(group, line, isThing ? 'fest' : isSubdued ? 'klein' : '');
          positionText(
            label,
            xs[column],
            y + height / 2 + (index - (lines.length - 1) / 2) * 1.22 * em,
            isSubdued ? em * 0.92 : em,
            'start',
            xs[column + 1] - xs[column] - 0.35 * em,
          );
          labels.push(label);
        });
        rememberSpot(
          group,
          `${i + 1},${column + 1}`,
          xs[column] - 0.35 * em,
          y + 2,
          xs[column + 1] - 0.5 * em,
          y + height - 2,
        );
      });
      rememberSpot(
        group,
        `z${i + 1}`,
        area.x - 0.35 * em,
        y + 2,
        area.x + area.width + 0.1 * em,
        y + height - 2,
      );
      if (labels.length)
        await writeTexts(
          labels,
          isInstant,
          writingTime(
            labels.reduce((sum, label) => sum + label.textContent.length, 0),
            6,
            130,
            380,
          ),
        );
      y += height;
      if (i === 0)
        await drawStroke(group, `M${area.x},${y}H${area.x + area.width}`, isInstant, 170, 'achse');
      else if (i < form.zeilen.length - 1)
        addSvg('path', { class: 'haar', d: `M${area.x},${y}H${area.x + area.width}` }, group);
    }
    for (let column = 0; column < form.spalten.length; column++)
      rememberSpot(
        group,
        `s${column + 1}`,
        xs[column] - 0.35 * em,
        bodyTop + 2,
        xs[column + 1] - 0.5 * em,
        y - 2,
      );
  },
  async liste(group, form, isInstant) {
    const area = fitForm(form, group, 38),
      em = area.em;
    let y = await drawHeading(group, form, area, isInstant);
    for (const [i, entry] of form.eintraege.entries()) {
      const height = (entry.length * 1.3 + 0.55) * em,
        middleY = y + (0.275 + 0.65) * em,
        indent = form.art === 'punkte' ? 1.05 : form.eintraege.length > 9 ? 1.9 : 1.5,
        x = area.x + (form.art === 'haken' ? 0.5 : 0.17) * em,
        sign = addSvg('g', { class: 'zeichen' }, group);
      rememberSpot(group, `z${i + 1}`, area.x - 2, y + 1, area.x + area.width + 2, y + height - 1);
      if (form.art === 'haken')
        await drawStroke(
          sign,
          `M${x - 0.38 * em},${middleY + 0.02 * em}L${x - 0.1 * em},${middleY + 0.32 * em}L${x + 0.42 * em},${middleY - 0.4 * em}`,
          isInstant,
          110,
        );
      else if (form.art === 'zahlen') {
        const label = addText(sign, String(i + 1), 'fest t-mint');
        positionText(label, area.x, middleY, em, 'start');
        label.style.clipPath = 'none';
      } else addSvg('circle', { class: 'scheibe', cx: x, cy: middleY, r: 0.16 * em }, sign);
      const labels = entry.map((line, index) => {
        const label = addText(group, line);
        positionText(
          label,
          area.x + indent * em,
          y + (0.275 + 0.65 + index * 1.3) * em,
          em,
          'start',
          area.width - indent * em,
        );
        return label;
      });
      for (const label of labels)
        await writeText(label, isInstant, writingTime(label.textContent.length, 8, 110, 330));
      y += height;
    }
  },
  async balken(group, form, isInstant) {
    const area = fitForm(form, group, 40),
      em = area.em,
      bars = form.werte,
      bodyTop = await drawHeading(group, form, area, isInstant),
      names = bars.map(bar => addText(group, (bar.symbol ? bar.symbol + ' ' : '') + bar.name)),
      nameWidth = Math.max(form.namen, ...names.map(textWidth)),
      left =
        area.x +
        ((form.oben ? 0 : nameWidth + 1.1) +
          (form.werte.some(bar => bar.wert < 0) ? form.zahl : 0)) *
          em,
      perBar = Math.min((area.y + area.height - bodyTop) / bars.length / em, form.oben ? 3.9 : 3.2),
      right = area.x + area.width - form.zahl * em;
    const highest = Math.max(...bars.map(bar => bar.wert), 0),
      lowest = Math.min(...bars.map(bar => bar.wert), 0),
      toX = value => left + ((value - lowest) / (highest - lowest || 1)) * (right - left),
      zeroX = toX(0),
      isColored = isClassic() || form.farbe || bars.some(bar => bar.farbe),
      // without colours from Claude one is mint: the one it is about, otherwise the largest
      emphasized = (form.hervor || []).length
        ? form.hervor
        : [`z${bars.findIndex(bar => bar.wert === highest) + 1}`];
    const formatValue = (value, digits) => {
      const [whole, fraction] = value.toFixed(digits).split('.');
      return (
        whole.replace(/\B(?=(\d{3})+(?!\d))/g, '’') +
        (fraction ? '.' + fraction : '') +
        (form.einheit ? (form.einheit === '%' ? '%' : ' ' + form.einheit) : '')
      );
    };
    if (lowest < 0)
      await drawStroke(
        group,
        `M${zeroX},${bodyTop + 0.1 * em}V${area.y + area.height - 0.1 * em}`,
        isInstant,
        120,
        'achse',
      );
    for (const [i, bar] of bars.entries()) {
      const isEmphasized = isColored || emphasized.includes(`z${i + 1}`),
        barGroup = addSvg(
          'g',
          {
            class:
              'f-' +
              (isColored ? bar.farbe || form.farbe || 'mint' : isEmphasized ? 'mint' : 'still'),
          },
          group,
        ),
        y = bodyTop + (i * perBar + (form.oben ? perBar / 2 + 0.55 : perBar / 2)) * em,
        endX = toX(bar.wert),
        isRight = bar.wert >= 0;
      rememberSpot(
        group,
        `z${i + 1}`,
        area.x - 0.3 * em,
        y - (form.oben ? 1.75 : 0.85) * em,
        area.x + area.width + 2,
        y + (form.oben ? 0.75 : 0.85) * em,
      );
      const name = names[i];
      if (isEmphasized && !isColored) name.setAttribute('class', 'fest');
      if (form.oben) positionText(name, area.x, y - 1.15 * em, em, 'start', area.width);
      else positionText(name, area.x, y, em, 'start', (nameWidth + 0.6) * em);
      const rect = addSvg(
          'rect',
          {
            class: 'balken',
            y: y - 0.3 * em,
            height: 0.6 * em,
            rx: 0.3 * em,
            x: Math.min(zeroX, endX),
            width: 0,
          },
          barGroup,
        ),
        valueLabel = addSvg(
          'text',
          {
            class: 'fest',
            'font-size': em,
            y: y + 0.34 * em,
            'text-anchor': isRight ? 'start' : 'end',
          },
          barGroup,
        );
      name.style.clipPath = 'none';
      await runProgress(260, isInstant, progress => {
        const eased = 1 - (1 - progress) ** 3,
          x = zeroX + (endX - zeroX) * eased;
        const width = Math.max(Math.abs(x - zeroX), 0.16 * em),
          radius = Math.min(0.3 * em, width / 2);
        rect.setAttribute('x', isRight ? zeroX : zeroX - width);
        rect.setAttribute('width', width);
        rect.setAttribute('rx', radius);
        rect.setAttribute('ry', radius);
        valueLabel.setAttribute('x', zeroX + (isRight ? 1 : -1) * (width + 0.5 * em));
        valueLabel.textContent = (
          progress < 1 ? formatValue(bar.wert * eased, bar.stellen) : bar.zeige
        ).replace(/^-/, '−');
        leadPen(x, y, isInstant);
      });
    }
  },
  async anteile(group, form, isInstant) {
    const area = fitForm(form, group, 40),
      em = area.em,
      bodyTop = await drawHeading(group, form, area, isInstant),
      height = area.y + area.height - bodyTop,
      count = form.werte.length,
      total = form.werte.reduce((sum, part) => sum + part.wert, 0),
      labelSpace = (form.namen + 5) * em; // labelSpace: dot, name and number
    const perRow = Math.min(1.9 * em, form.unten ? 1.75 * em : height / count),
      outerRadius =
        Math.min(
          8 * em,
          form.unten
            ? Math.min((height - count * perRow - 1.1 * em) / 2, area.width / 2)
            : Math.min(height / 2, (area.width - labelSpace - 2 * em) / 2),
        ) -
        0.1 * em,
      centerX = area.x + outerRadius + 0.1 * em,
      centerY = form.unten
        ? bodyTop + outerRadius + 0.1 * em
        : bodyTop + Math.min(height / 2, Math.max(outerRadius + 0.1 * em, (count * perRow) / 2)),
      thickness = 0.3,
      ringRadius = outerRadius * (1 - thickness / 2);
    group.extraMargin = (outerRadius * thickness) / 2; // this far the ring reaches beyond its line
    const isColored = isClassic() || form.werte.some(part => part.farbe),
      opacityOf = i => (isColored ? 1 : ([1, 0.62, 0.4, 0.26, 0.18, 0.13, 0.1, 0.08][i] ?? 0.08)),
      order = form.werte
        .map((part, i) => [part.wert, i])
        .sort((sum, b) => b[0] - sum[0])
        .map(pair => pair[1]),
      // without colours from Claude: one mint in steps, the largest part the strongest
      colors = form.werte.map(part => part.farbe);
    const used = new Map(),
      freeInks = INKS.filter(ink => !colors.includes(ink));
    let uncolored = 0;
    // what Claude does not colour gets a colour that nobody has yet; only when all are used do they
    // come again, paler
    const styles = colors.map(given => {
      const ink =
          given || (freeInks.length ? freeInks : INKS)[uncolored++ % (freeInks.length || 5)],
        uses = used.get(ink) || 0;
      used.set(ink, uses + 1);
      return [ink, [1, 0.55, 0.32][uses] ?? 0.2];
    });
    let angleFrom = -Math.PI / 2;
    const legendX = form.unten ? area.x + 0.3 * em : centerX + outerRadius + 2.1 * em,
      legendRight = Math.min(legendX - 0.3 * em + labelSpace + 1.5 * em, area.x + area.width),
      percentOf = part => {
        const percent = (part.wert / total) * 100;
        return (percent < 1 ? '<1' : Math.round(percent)) + '%';
      };
    for (const [i, part] of form.werte.entries()) {
      const color = isColored ? styles[i][0] : 'mint',
        partGroup = addSvg('g', { class: 'f-' + color }, group),
        angleTo = angleFrom + (part.wert / total) * Math.PI * 2,
        gap = count > 1 ? Math.min(1.6 / ringRadius, 0.03) : 0,
        pointAt = (angle, radius) =>
          `${(centerX + Math.cos(angle) * radius).toFixed(2)},${(centerY + Math.sin(angle) * radius).toFixed(2)}`,
        opacity = isColored ? styles[i][1] : opacityOf(order.indexOf(i));
      const from = angleFrom + gap,
        to = Math.max(angleTo - gap, from + 0.01),
        isLargeArc = to - from > Math.PI ? 1 : 0,
        path =
          count === 1
            ? `M${pointAt(-Math.PI / 2, ringRadius)}A${ringRadius},${ringRadius} 0 1 1 ${pointAt(Math.PI / 2, ringRadius)}A${ringRadius},${ringRadius} 0 1 1 ${pointAt(-Math.PI / 2, ringRadius)}`
            : `M${pointAt(from, ringRadius)}A${ringRadius},${ringRadius} 0 ${isLargeArc} 1 ${pointAt(to, ringRadius)}`;
      const arc = addSvg(
          'path',
          { class: 'ring', d: path, 'stroke-width': outerRadius * thickness, opacity },
          partGroup,
        ),
        length = arc.getTotalLength(),
        y = form.unten
          ? centerY + outerRadius + 1.1 * em + (i + 0.5) * perRow
          : centerY + (i - (count - 1) / 2) * perRow;
      arc.style.strokeDasharray = length;
      arc.style.strokeDashoffset = length;
      rememberSpot(
        group,
        `z${i + 1}`,
        legendX - 0.6 * em,
        y - 0.85 * em,
        legendRight + 0.3 * em,
        y + 0.85 * em,
      );
      await runProgress(clamp((part.wert / total) * 900, 90, 420), isInstant, progress => {
        arc.style.strokeDashoffset = length * (1 - progress);
        const point = arc.getPointAtLength(length * progress);
        leadPen(point.x, point.y, isInstant);
      });
      addSvg('circle', { class: 'scheibe', cx: legendX, cy: y, r: 0.3 * em, opacity }, partGroup);
      const label = addText(group, `${part.symbol ? part.symbol + ' ' : ''}${part.name}`),
        valueLabel = addText(partGroup, percentOf(part), 'fest'),
        valueWidth = 2.6 * em;
      positionText(
        label,
        legendX + 0.9 * em,
        y,
        em,
        'start',
        legendRight - legendX - 1 * em - valueWidth,
      );
      positionText(valueLabel, legendRight, y, em, 'end');
      await writeTexts([label, valueLabel], isInstant, 130);
      angleFrom = angleTo;
    }
    if (outerRadius > 3.1 * em && count > 1) {
      // In the middle stands the largest part: that is what one should remember.
      const part = form.werte[order[0]],
        label = addText(group, percentOf(part), 'zahl'),
        numberEm = Math.min(0.5 * outerRadius, (1.25 * outerRadius) / textWidth(label)),
        nameLabel = outerRadius > 4.6 * em ? addText(group, part.name, 'klein') : null,
        nameEm = Math.min(0.92 * em, nameLabel ? (0.98 * outerRadius) / textWidth(nameLabel) : em),
        hasName = nameLabel && nameEm > 0.76 * em;
      if (nameLabel && !hasName) nameLabel.remove();
      positionText(label, centerX, centerY - (hasName ? 0.42 * em : 0), numberEm);
      await writeText(label, isInstant, 140);
      if (hasName) {
        positionText(nameLabel, centerX, centerY + 0.42 * numberEm + 0.3 * em, nameEm);
        await writeText(nameLabel, isInstant, 90);
      }
    }
  },
  async zeitstrahl(group, form, isInstant) {
    if (form.hoch) return drawTimelineDown(group, form, isInstant);
    const area = fitForm(form, group, 38),
      em = area.em,
      bodyTop = await drawHeading(group, form, area, isInstant),
      count = form.werte.length,
      height = area.y + area.height - bodyTop,
      slotWidth = form.feld * em,
      y = form.wechsel ? bodyTop + height / 2 : bodyTop + 0.6 * em;
    const isFlush = !form.wechsel,
      xs = form.werte.map((_, i) =>
        isFlush
          ? area.x +
            0.33 * em +
            i * (count > 1 ? (area.width - slotWidth + 0.4 * em) / (count - 1) : 0)
          : area.x + slotWidth / 2 + i * (count > 1 ? (area.width - slotWidth) / (count - 1) : 0),
      ); // if everything is below, it starts flush under its dot
    await drawStroke(
      group,
      `M${isFlush ? xs[0] : area.x},${y}H${area.x + area.width}`,
      isInstant,
      320,
    );
    for (const [i, entry] of form.werte.entries()) {
      const isUpwards = form.wechsel && i % 2 === 1,
        entryGroup = addSvg('g', { class: 'f-' + (entry.farbe || 'mint') }, group),
        x = xs[i],
        direction = isUpwards ? -1 : 1;
      const rows = [
          ...(entry.symbol ? ['*'] : []),
          0,
          ...entry.zeilen.map((_, index) => index + 1),
        ],
        order = isUpwards ? [...rows].reverse() : rows,
        heightOf = row => (row === '*' ? 1.7 : 1.25);
      dotOnLine(entryGroup, x, y, 0.33 * em);
      leadPen(x, y, isInstant);
      let distance = 0.95;
      const labels = [];
      for (const row of order) {
        const middleY = y + direction * (distance + heightOf(row) / 2) * em;
        distance += heightOf(row);
        if (row === '*') {
          popEmoji(group, entry.symbol, isFlush ? x + 0.4 * em : x, middleY, em * 1.4, isInstant);
          continue;
        }
        const label = addText(
          row ? group : entryGroup,
          row ? entry.zeilen[row - 1] : entry.name,
          row ? 'leiser' : 'fest',
        );
        positionText(
          label,
          isFlush ? x - 0.33 * em : x,
          middleY,
          row ? em * 0.95 : em * 1.05,
          isFlush ? 'start' : 'middle',
          slotWidth - 0.5 * em,
        );
        labels.push(label);
      }
      rememberSpot(
        group,
        `z${i + 1}`,
        isFlush ? x - 0.6 * em : x - slotWidth / 2 + 2,
        isUpwards ? y - (distance + 0.1) * em : y - 0.7 * em,
        isFlush ? x + slotWidth - 0.9 * em : x + slotWidth / 2 - 2,
        isUpwards ? y + 0.7 * em : y + (distance + 0.1) * em,
      );
      for (const label of isUpwards ? labels.reverse() : labels)
        await writeText(label, isInstant, writingTime(label.textContent.length, 9, 70, 170));
    }
  },
  async netz(group, form, isInstant) {
    const area = fitForm(form, group, 34),
      em = area.em,
      bodyTop = await drawHeading(group, form, area, isInstant),
      drawnNodes = new Set(),
      openWays = new Set(form.wege),
      lineGroup = addSvg('g', {}, group),
      wantedWidth = form.wege.length ? Math.max(area.width / em, form.b) : form.b,
      wantedHeight = form.wege.length
        ? Math.max((area.y + area.height - bodyTop) / em, form.h)
        : form.h;
    // If there is more space, the nodes move apart until they touch the edge; their writing stays.
    // A way goes along, its bend too, and ends at the box again.
    const spreadBy = (total, wanted, pick) =>
        Math.max(
          1,
          Math.min(
            2.6,
            ...form.kaesten.map(node => {
              const [start, size] = pick(node),
                distance = Math.abs(start + size / 2 - total / 2);
              return distance > 0.05 ? (wanted / 2 - size / 2) / distance : 99;
            }),
          ),
        ),
      spreadX = spreadBy(form.b, wantedWidth, node => [node.l, node.b]),
      busBottom = form.faeden ? Math.max(...form.kaesten.map(node => node.o + node.h)) : 0,
      spreadY = form.faeden
        ? clamp((wantedHeight - busBottom) / (form.h - busBottom), 1, 1.9)
        : spreadBy(form.h, wantedHeight, node => [node.o, node.h]);
    const toX = value => area.x + (wantedWidth / 2 + (value - form.b / 2) * spreadX) * em,
      toY = value =>
        bodyTop +
        (form.faeden
          ? Math.min(value, busBottom) + Math.max(value - busBottom, 0) * spreadY
          : wantedHeight / 2 + (value - form.h / 2) * spreadY) *
          em,
      toPoint = ([x, y]) => [toX(x), toY(y)];
    const areDots =
      !isClassic() &&
      !form.faeden &&
      form.wege.length > 1 &&
      // S, A, B: dots on a line, the name next to them
      form.kaesten.every(
        node => !node.symbol && node.zeilen.length === 1 && node.zeilen[0].length <= 2,
      );
    const places = form.kaesten.map(node => ({
      x: toX(node.l + node.b / 2),
      y: toY(node.o + node.h / 2),
      halfWidth: areDots ? 0.34 * em : (node.b * em) / 2,
      halfHeight: areDots ? 0.34 * em : (node.h * em) / 2,
    }));
    const rimPoint = (place, [x, y], gap = areDots ? 0 : 0.3) => {
        const dx = x - place.x,
          dy = y - place.y,
          share = areDots
            ? (0.55 * em) / Math.max(Math.hypot(dx, dy), 1)
            : Math.min(
                dx ? (place.halfWidth + gap * em) / Math.abs(dx) : 9e9,
                dy ? (place.halfHeight + gap * em) / Math.abs(dy) : 9e9,
              );
        return dx || dy ? [place.x + dx * share, place.y + dy * share] : [x, y];
      },
      curveAt = (from, control, to, share) =>
        [0, 1].map(
          i =>
            (1 - share) ** 2 * from[i] +
            2 * share * (1 - share) * control[i] +
            share * share * to[i],
        );
    // Which ways are mint: those that matter (hervor names their nodes in order), otherwise all,
    // unless everything is connected to everything.
    const path = mainPath(form),
      isMain = way =>
        path.some(
          (id, i) =>
            i &&
            ((id === form.kaesten[way.nach].id && path[i - 1] === form.kaesten[way.von].id) ||
              (id === form.kaesten[way.von].id && path[i - 1] === form.kaesten[way.nach].id)),
        ),
      isSubdued = way =>
        path.length ? !isMain(way) : !isClassic() && form.wege.length > form.kaesten.length + 2;
    const occupied = places.map(place => [
        place.x - place.halfWidth - 4,
        place.y - place.halfHeight - 2,
        place.x + place.halfWidth + 4,
        place.y + place.halfHeight + 2,
      ]),
      center = [area.x + (wantedWidth * em) / 2, bodyTop + (wantedHeight * em) / 2],
      wayPoints = new Map(
        form.faeden
          ? []
          : form.wege.map(way => {
              const control = toPoint(way.c),
                from = rimPoint(places[way.von], control),
                to = rimPoint(places[way.nach], control);
              return [
                way,
                Array.from({ length: 101 }, (_, i) => curveAt(from, control, to, i / 100)),
              ];
            }),
      );
    let occupiedHere = null;
    const nameSpot = i => {
      const place = places[i],
        directions = form.wege
          .filter(way => way.von === i || way.nach === i)
          .map(way => {
            const [x, y] = toPoint(way.c);
            return Math.atan2(y - place.y, x - place.x);
          });
      let best = 0,
        widest = -1;
      for (const angle of [
        -Math.PI / 2,
        Math.PI / 2,
        Math.PI,
        0,
        -Math.PI * 0.75,
        -Math.PI / 4,
        Math.PI * 0.75,
        Math.PI / 4,
      ]) {
        const free = Math.min(
          9,
          ...directions.map(direction =>
            Math.abs(Math.atan2(Math.sin(direction - angle), Math.cos(direction - angle))),
          ),
        );
        if (free > widest + 0.12) {
          widest = free;
          best = angle;
        }
      }
      return [place.x + Math.cos(best) * 0.95 * em, place.y + Math.sin(best) * 1.05 * em];
    };
    for (const [i, node] of form.kaesten.entries()) {
      const isImportant = path.includes(node.id),
        nodeGroup = addSvg(
          'g',
          {
            class:
              'f-' +
              (node.farbe ||
                form.farbe ||
                (path.length && !isImportant && areDots ? 'neben' : 'mint')),
          },
          group,
        ),
        place = places[i],
        left = place.x - place.halfWidth,
        top = place.y - place.halfHeight,
        right = place.x + place.halfWidth,
        bottom = place.y + place.halfHeight;
      group.spots[node.id] = { left, top, right, bottom, hasMargin: true };
      if (form.faeden) {
        const [threadX, threadFrom, threadTo] = form.faeden[i];
        const thread = addSvg(
          'path',
          { class: 'faden', d: `M${toX(threadX)},${toY(threadFrom) + 2}V${toY(threadTo)}` },
          lineGroup,
        );
        if (!reducedMotion && !isInstant()) thread.animate([{ opacity: 0 }, {}], { duration: 400 });
      }
      if (areDots) {
        dotOnLine(nodeGroup, place.x, place.y, (isImportant || !path.length ? 0.34 : 0.26) * em);
        leadPen(place.x, place.y, isInstant);
        const label = addText(group, node.zeilen[0], 'hof fest'),
          [x, y] = nameSpot(i);
        positionText(label, x, y, em);
        occupied.push([x - 0.5 * em, y - 0.6 * em, x + 0.5 * em, y + 0.6 * em]);
        await writeText(label, isInstant, 80);
      } else {
        await drawNodeArea(
          nodeGroup,
          left,
          top,
          right,
          bottom,
          em,
          isInstant,
          !!node.farbe || isImportant,
        );
        await drawContent(nodeGroup, node, left, top, right, bottom, em, isInstant);
      }
      drawnNodes.add(i);
      for (const way of openWays)
        if (drawnNodes.has(way.von) && drawnNodes.has(way.nach)) {
          openWays.delete(way);
          const control = toPoint(way.c),
            from = form.faeden ? toPoint(way.a) : rimPoint(places[way.von], control),
            to = form.faeden ? toPoint(way.b) : rimPoint(places[way.nach], control),
            angle = Math.atan2(to[1] - control[1], to[0] - control[0]),
            lineClass = 'weg-linie' + (isSubdued(way) ? ' leise' : '');
          await drawStroke(lineGroup, `M${from}Q${control} ${to}`, isInstant, 120, lineClass);
          await drawStroke(lineGroup, arrowHead(...to, angle, 0.5 * em), isInstant, 40, lineClass);
          if (way.text) {
            // As far next to the way as where tafel.netz found space.
            const label = addText(group, way.text, 'klein hof'),
              wayEm = em * 0.85,
              labelWidth = Math.min(textWidth(label) * wayEm * 1.1, way.tb * em * 1.06),
              labelHeight = 0.95 * wayEm;
            let best = null,
              lowest = 9e9;
            for (const share of [0.5, 0.42, 0.58, 0.34, 0.66])
              for (const side of [1, -1])
                for (const isVertical of [0, 1]) {
                  // Next to the way: at the side where it is steep, above or below where it is
                  // flat.
                  const [onX, onY] = curveAt(from, control, to, share),
                    normal = [to[1] - from[1], from[0] - to[0]],
                    length = Math.hypot(...normal) || 1,
                    normalX = normal[0] / length,
                    normalY = normal[1] / length,
                    distance =
                      (labelWidth / 2) * Math.abs(normalX) +
                      (labelHeight / 2) * Math.abs(normalY) +
                      0.45 * wayEm,
                    slope = Math.abs(isVertical ? normalY : normalX);
                  if (slope < 0.3) continue;
                  const x = onX + (isVertical ? 0 : (side * Math.sign(normalX) * distance) / slope),
                    y = onY + (isVertical ? (side * Math.sign(normalY) * distance) / slope : 0),
                    box = [
                      x - labelWidth / 2,
                      y - labelHeight / 2,
                      x + labelWidth / 2,
                      y + labelHeight / 2,
                    ],
                    overlapWith = taken =>
                      (Math.max(0, Math.min(box[2], taken[2]) - Math.max(box[0], taken[0])) *
                        Math.max(0, Math.min(box[3], taken[3]) - Math.max(box[1], taken[1]))) /
                      (em * em);
                  const outside =
                      Math.max(
                        area.x - box[0],
                        box[2] - area.x - wantedWidth * em,
                        bodyTop - box[1],
                        box[3] - bodyTop - wantedHeight * em,
                        0,
                      ) / em,
                    foreign = [...wayPoints].reduce(
                      (sum, [other, points]) =>
                        other === way
                          ? sum
                          : sum +
                            points.filter(
                              ([pointX, pointY]) =>
                                pointX > box[0] - 0.5 * em &&
                                pointX < box[2] + 0.5 * em &&
                                pointY > box[1] - 0.3 * em &&
                                pointY < box[3] + 0.3 * em,
                            ).length,
                      0,
                    ),
                    cost =
                      8 * occupied.reduce((sum, taken) => sum + overlapWith(taken), 0) +
                      0.5 * foreign +
                      12 * outside +
                      (distance / slope / em) * 0.3 +
                      Math.abs(share - 0.5) -
                      (0.012 * Math.hypot(x - center[0], y - center[1])) / em +
                      (form.faeden && side * Math.sign(normalY) > 0 && isVertical ? 5 : 0);
                  if (cost < lowest) {
                    lowest = cost;
                    best = [x, y];
                    occupiedHere = box;
                  }
                }
            occupied.push(occupiedHere);
            positionText(label, best[0], best[1], wayEm, 'middle', way.tb * em * 1.06);
            await writeText(label, isInstant, writingTime(way.text.length, 8, 60, 140));
          }
        }
    }
  },
  async feld(group, form, isInstant) {
    const area = fitForm(form, group, 40),
      em = area.em,
      bodyTop = await drawHeading(group, form, area, isInstant),
      cellWidth = form.zellb * em,
      cellHeight = 2.1 * em,
      count = form.zellen.length,
      perRow = form.je || count,
      rowHeight = (form.zeiger.length ? 5.7 : 3.5) * em;
    const cellX = i => area.x + (i % perRow) * cellWidth,
      cellY = i => bodyTop + Math.floor(i / perRow) * rowHeight;
    for (let rowStart = 0; rowStart < count; rowStart += perRow) {
      const top = cellY(rowStart),
        inRow = Math.min(perRow, count - rowStart);
      await drawNodeArea(
        group,
        area.x,
        top,
        area.x + cellWidth * inRow,
        top + cellHeight,
        em,
        isInstant,
      );
      for (let i = 1; i < inRow; i++)
        addSvg(
          'path',
          {
            class: 'haar kraeftig',
            d: `M${area.x + i * cellWidth},${top + 2}V${top + cellHeight - 2}`,
          },
          group,
        );
      const labels = form.zellen.slice(rowStart, rowStart + perRow).map((cell, i) => {
        group.spots[`z${rowStart + i + 1}`] = {
          left: area.x + i * cellWidth + 4,
          top: top + 4,
          right: area.x + (i + 1) * cellWidth - 4,
          bottom: top + cellHeight - 4,
          hasMargin: true,
        };
        const label = addText(group, cell);
        positionText(
          label,
          area.x + (i + 0.5) * cellWidth,
          top + cellHeight / 2,
          em,
          'middle',
          cellWidth - 0.5 * em,
        );
        return label;
      });
      await writeTexts(labels, isInstant, writingTime(inRow, 50, 160, 480));
    }
    form.zellen.forEach((_, i) => {
      const label = addText(group, String(i), 'klein');
      positionText(label, cellX(i) + 0.5 * cellWidth, cellY(i) + cellHeight + 0.55 * em, em * 0.66);
      label.style.clipPath = 'none';
    });
    for (const [i, pointer] of form.zeiger.entries()) {
      const pointerGroup = addSvg('g', { class: 'f-' + ['gelb', 'blau', 'rot', 'mint'][i] }, group),
        x =
          cellX(pointer.index) +
          0.5 * cellWidth +
          form.zeiger.filter((earlier, other) => other < i && earlier.index === pointer.index)
            .length *
            0.5 *
            em,
        y = cellY(pointer.index) + cellHeight + 1.1 * em;
      await drawStroke(pointerGroup, `M${x},${y + 1.1 * em}L${x + 0.5},${y}`, isInstant, 90);
      await drawStroke(pointerGroup, arrowHead(x + 0.5, y, -Math.PI / 2, 0.5 * em), isInstant, 40);
      if (pointer.text) {
        const label = addText(pointerGroup, pointer.text, 'bunt');
        positionText(
          label,
          clamp(
            x,
            area.x + (textWidth(label) * em) / 2,
            area.x + area.width - (textWidth(label) * em) / 2,
          ),
          y + 1.65 * em,
          em,
        );
        await writeText(label, isInstant, 90);
      }
    }
  },
  async abbildung(group, form, isInstant) {
    // A part of a paper (papers.py): a bright sheet, below it where it is from; form.stelle: what
    // matters, framed.
    const area = fitForm(form, group, 34),
      padding = 0.3 * area.em,
      bottom = area.y + area.height - 1.7 * area.em,
      sheet = addSvg('g', { class: 'papier' }, group);
    addSvg(
      'rect',
      {
        x: area.x,
        y: area.y,
        width: area.width,
        height: bottom - area.y,
        rx: Math.min(0.4 * area.em, 12),
      },
      sheet,
    );
    addSvg(
      'image',
      {
        href: form.bild,
        x: area.x + padding,
        y: area.y + padding,
        width: area.width - 2 * padding,
        height: bottom - area.y - 2 * padding,
      },
      sheet,
    );
    if (!reducedMotion && !isInstant()) {
      guidePen(area.x, area.y, area.x + area.width, bottom);
      sheet.animate([{ opacity: 0, transform: 'translateY(10px)' }, {}], {
        duration: 340,
        easing: 'cubic-bezier(.2,.8,.2,1)',
      });
      await wait(260);
    }
    const label = addText(group, form.unter, 'klein');
    positionText(
      label,
      area.x + padding,
      bottom + 0.85 * area.em,
      area.em * 0.8,
      'start',
      area.width - 2 * padding,
    );
    await writeText(label, isInstant, 160);
    if (form.stelle) {
      const [fromX, fromY, toX, toY] = form.stelle,
        atX = share => area.x + padding + share * (area.width - 2 * padding),
        atY = share => area.y + padding + share * (bottom - area.y - 2 * padding);
      await drawStroke(
        addSvg('g', { class: 'papier stelle' }, group),
        roughBox(atX(fromX) - 4, atY(fromY) - 4, atX(toX) + 4, atY(toY) + 4, 9),
        isInstant,
        420,
        'strich',
      );
    }
  },
  async code(group, form, isInstant) {
    const area = fitForm(form, group, 26),
      em = area.em,
      lineHeight = 1.45 * em,
      colorRules = [
        [/^(?:\/\/|#(?!include|define|if|endif)|--).*/, 'matt'],
        [/^(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/, 'gelb'],
        [/^\d[\w.]*/, 'mint'],
        [/^[A-Za-z_]\w*/, ''],
        [/^\s+|^./su, ''],
      ];
    const keywords = new Set(
      'if else elif for while do switch case break continue return def class import from as with in is not and or lambda None True False try except finally raise yield int long short char float double void bool unsigned signed const static struct enum typedef sizeof new delete public private protected final null nullptr true false this self let var function async await export default template typename namespace using include define match fn mut impl pub use select where group order by insert update SELECT FROM WHERE GROUP ORDER BY JOIN ON AS'.split(
        ' ',
      ),
    );
    if (isClassic())
      await drawFrame(
        group,
        area.x,
        area.y,
        area.x + area.width,
        area.y + area.height,
        em,
        isInstant,
        200,
      );
    else
      addSvg(
        'rect',
        { class: 'flaeche', x: area.x, y: area.y, width: area.width, height: area.height, rx: 13 },
        group,
      );
    // If a line is too wide (the font for code is not equally wide on every computer), all get
    // smaller: a single smaller line would no longer stand below its indentation.
    const lines = form.zeilen.map(line => {
        if (!line.trim()) return null;
        const label = addSvg('text', { class: 'code', 'font-size': 40 }, group);
        label.style.clipPath = 'inset(-40% 110% -40% -10%)';
        for (let rest = line; rest; ) {
          const [match, kind] = colorRules
              .map(([rule, name]) => [rule.exec(rest), name])
              .find(found => found[0]),
            span = addSvg('tspan', {}, label);
          span.textContent = match[0];
          const color = kind || (keywords.has(match[0]) ? 'blau' : '');
          if (color) span.setAttribute('class', 'c-' + color);
          rest = rest.slice(match[0].length);
        }
        return label;
      }),
      codeEm = Math.min(
        em,
        (area.width - 2.8 * em) /
          Math.max(...lines.map(label => (label ? textWidth(label) : 0)), 0.1),
      );
    for (const [i, line] of form.zeilen.entries()) {
      const y = area.y + 0.55 * em + (i + 0.5) * lineHeight,
        number = form.nummern ? form.nummern[i] : i + 1,
        numberLabel = addText(group, number ? String(number) : '', 'code matt');
      positionText(numberLabel, area.x + 1.5 * em, y, em * 0.8, 'end');
      numberLabel.style.clipPath = 'none';
      if (number)
        rememberSpot(
          group,
          `z${number}`,
          area.x + 4,
          y - lineHeight / 2 + 1,
          area.x + area.width - 4,
          y + lineHeight / 2 - 1,
        );
      else {
        const spotBefore = group.spots[`z${Math.max(...form.nummern.slice(0, i))}`];
        if (spotBefore) spotBefore.bottom = y + lineHeight / 2 - 1;
      }
      const label = lines[i];
      if (!label) continue;
      positionText(label, area.x + 2.3 * em, y, codeEm, 'start');
      await writeText(label, isInstant, writingTime(line.trim().length, 7, 60, 260));
    }
  },
  async skizze(group, form, isInstant) {
    const area = fitForm(form, group, 34),
      em = area.em,
      bodyTop = await drawHeading(group, form, area, isInstant),
      [boxX, boxY, boxWidth, boxHeight] = form.box,
      marginX = form.rand * em,
      marginY = form.rand * 0.7 * em,
      scale = Math.min(
        (area.width - 2 * marginX) / boxWidth,
        (area.y + area.height - bodyTop - 2 * marginY) / boxHeight,
      );
    const offsetX = area.x + (area.width - boxWidth * scale) / 2,
      offsetY = bodyTop + (area.y + area.height - bodyTop - boxHeight * scale) / 2,
      toPoint = ([x, y]) => [offsetX + (x - boxX) * scale, offsetY + (y - boxY) * scale],
      toText = point => point.map(value => value.toFixed(1)).join(','),
      ink = [],
      words = [],
      areas = [],
      tipInk = [];
    const inkLine = (from, to) => {
      const steps = Math.max(2, Math.hypot(to[0] - from[0], to[1] - from[1]) / 9);
      for (let i = 0; i <= steps; i++)
        ink.push([
          from[0] + ((to[0] - from[0]) * i) / steps,
          from[1] + ((to[1] - from[1]) * i) / steps,
        ]);
    };
    const fillShape = (partGroup, path) => {
      const fill = addSvg('path', { class: 'grund', d: path }, partGroup);
      if (!reducedMotion && !isInstant()) fill.animate([{ opacity: 0 }, {}], { duration: 300 });
    };
    const isPointing = part => /^(pfeil|punkt)$/.test(part.art),
      hasCalmParts =
        !isClassic() &&
        form.teile.some(part => !part.farbe && isPointing(part)) &&
        // without colours from Claude: mint is what points or moves, the rest is drawn quietly
        form.teile.some(part => !isPointing(part) && part.art !== 'text');
    for (const part of form.teile) {
      const partGroup = addSvg(
          'g',
          {
            class:
              'f-' +
              (part.farbe || form.farbe || (hasCalmParts && !isPointing(part) ? 'umriss' : 'mint')),
          },
          group,
        ),
        points = part.punkte.map(toPoint),
        first = points[0],
        last = points.at(-1),
        radius = part.r * scale,
        inkFrom = ink.length;
      let center = [(first[0] + last[0]) / 2, (first[1] + last[1]) / 2],
        innerWidth = 0;
      const stroke = async (path, duration) => {
        for (const stroke of await drawStroke(partGroup, path, isInstant, duration))
          if (part.gestrichelt) {
            stroke.classList.add('gestrichelt');
            stroke.style.strokeDasharray = '';
          }
      };
      if (part.art === 'text') {
        words.push({ part, group: partGroup, isFree: true, spots: [first], anchors: [first] });
        continue;
      }
      if (part.art === 'punkt') {
        for (const point of points) {
          addSvg(
            'circle',
            { class: 'scheibe', cx: point[0], cy: point[1], r: 0.24 * em },
            partGroup,
          );
          ink.push(point);
          leadPen(...point, isInstant);
          await runProgress(60, isInstant, () => {});
        }
        center = first;
      }
      if (part.art === 'linie' || part.art === 'pfeil') {
        await stroke(
          points.length > 3 ? smoothOpen(points) : 'M' + points.map(toText).join('L'),
          170,
        );
        if (points.length > 3) {
          const curve = partGroup.querySelector('path'),
            length = curve.getTotalLength();
          for (let distance = 0; distance <= length; distance += 9) {
            const point = curve.getPointAtLength(distance);
            ink.push([point.x, point.y]);
          }
        } else points.slice(1).forEach((point, i) => inkLine(points[i], point));
        if (part.art === 'pfeil') {
          const before = points.at(-2);
          const angle = Math.atan2(last[1] - before[1], last[0] - before[0]);
          await drawStroke(partGroup, arrowHead(...last, angle, 0.62 * em), isInstant, 50);
          for (const turn of [-0.48, 0, 0.48])
            for (const share of turn ? [0.3, 0.62] : [0, 0.1, 0.2])
              tipInk.push([
                last[0] - Math.cos(angle + turn) * share * em,
                last[1] - Math.sin(angle + turn) * share * em,
              ]);
        }
        if (points.length > 2) center = points[Math.floor(points.length / 2)];
      }
      if (part.art === 'bogen') {
        const point = points[1],
          control = [
            2 * point[0] - (first[0] + last[0]) / 2,
            2 * point[1] - (first[1] + last[1]) / 2,
          ];
        await stroke(`M${toText(first)}Q${toText(control)} ${toText(last)}`, 170);
        for (let i = 0; i <= 14; i++) {
          const share = i / 14;
          ink.push([
            (1 - share) ** 2 * first[0] +
              2 * share * (1 - share) * control[0] +
              share * share * last[0],
            (1 - share) ** 2 * first[1] +
              2 * share * (1 - share) * control[1] +
              share * share * last[1],
          ]);
        }
        center = point;
      }
      if (part.art === 'kreis') {
        const steps = 40,
          outline = [];
        for (let i = 0; i <= steps + 2; i++) {
          const angle = -1.6 + (i / steps) * Math.PI * 2;
          const ellipseX = Math.cos(angle) * radius,
            ellipseY = Math.sin(angle) * part.r2 * scale,
            turn = (part.winkel * Math.PI) / 180;
          outline.push([
            first[0] + ellipseX * Math.cos(turn) - ellipseY * Math.sin(turn),
            first[1] + ellipseX * Math.sin(turn) + ellipseY * Math.cos(turn),
          ]);
        }
        if (part.gefuellt) fillShape(partGroup, smoothOpen(outline));
        await stroke(smoothOpen(outline), 220);
        ink.push(...outline);
        center = first;
        innerWidth = Math.min(radius, part.r2 * scale) * 1.5;
      }
      if (part.art === 'rechteck' || part.art === 'vieleck') {
        const corners =
            part.art === 'vieleck'
              ? points
              : [first, [last[0], first[1]], last, [first[0], last[1]]],
          path = 'M' + corners.map(toText).join('L') + 'Z';
        if (part.gefuellt) fillShape(partGroup, path);
        await stroke(path, 240);
        corners.forEach((point, i) => inkLine(point, corners[(i + 1) % corners.length]));
        center = [
          corners.reduce((sum, point) => sum + point[0], 0) / corners.length,
          corners.reduce((sum, point) => sum + point[1], 0) / corners.length,
        ];
        const xs = corners.map(point => point[0]),
          ys = corners.map(point => point[1]);
        innerWidth =
          (Math.max(...xs) - Math.min(...xs)) *
          (part.art === 'vieleck' && corners.length === 3 ? 0.5 : 0.84);
        const box = {
          left: Math.min(...xs),
          top: Math.min(...ys),
          right: Math.max(...xs),
          bottom: Math.max(...ys),
          isRectangle: part.art === 'rechteck',
        };
        areas.push(box);
        if (part.text)
          words.push({
            part,
            group: partGroup,
            innerWidth,
            center,
            box,
            inkFrom,
            inkTo: ink.length,
            contains: ([x, y]) =>
              x > box.left + 2 && x < box.right - 2 && y > box.top + 2 && y < box.bottom - 2,
            anchors: [center],
            spots: [
              center,
              [(Math.min(...xs) + Math.max(...xs)) / 2, Math.min(...ys)],
              [(Math.min(...xs) + Math.max(...xs)) / 2, Math.max(...ys)],
              [Math.min(...xs), center[1]],
              [Math.max(...xs), center[1]],
            ],
          });
        continue;
      }
      if (part.text)
        words.push({
          part,
          group: partGroup,
          innerWidth,
          center,
          inkFrom,
          inkTo: ink.length,
          contains:
            part.art === 'kreis' &&
            (([x, y]) => {
              const turn = (part.winkel * Math.PI) / 180,
                dx = x - first[0],
                dy = y - first[1];
              return (
                Math.hypot(
                  (dx * Math.cos(turn) + dy * Math.sin(turn)) / radius,
                  (dy * Math.cos(turn) - dx * Math.sin(turn)) / (part.r2 * scale),
                ) < 0.97
              );
            }),
          anchors:
            part.art === 'punkt'
              ? [first]
              : part.art === 'kreis'
                ? [first, ...ink.slice(inkFrom)]
                : middlePart(ink.slice(inkFrom), center),
          spots:
            part.art === 'kreis'
              ? [
                  first,
                  [first[0], first[1] - radius],
                  [first[0], first[1] + radius],
                  [first[0] + radius, first[1]],
                  [first[0] - radius, first[1]],
                ]
              : [
                  center,
                  [center[0] * 0.5 + last[0] * 0.5, center[1] * 0.5 + last[1] * 0.5],
                  [center[0] * 0.5 + first[0] * 0.5, center[1] * 0.5 + first[1] * 0.5],
                ],
        });
    }
    ink.push(...tipInk);
    await labelParts(words, ink, areas, area, bodyTop, em, isInstant);
  },
  async matrixprodukt(group, form, isInstant) {
    group.spots = {};
    // Row times column to watch: the row of A and the column of B light up, the calculation stands
    // below, the result flies to its place.
    const box = formBox(form),
      toText = value => String(+Number(value).toPrecision(6)).replace('-', '−'),
      texts = [form.a, form.b, form.c].map(matrix => matrix.map(row => row.map(toText))),
      markers = addSvg('g', {}, group);
    const labels = texts.map(matrix => matrix.map(row => row.map(value => addText(group, value)))),
      gap = 0.95,
      padding = 0.62;
    const columnWidths = labels.map(matrix =>
        matrix[0].map((_, column) => Math.max(0.55, ...matrix.map(row => textWidth(row[column])))),
      ),
      matrixWidths = columnWidths.map(
        widths =>
          2 * padding + widths.reduce((sum, width) => sum + width, 0) + gap * (widths.length - 1),
      ),
      rowCount = Math.max(form.a.length, form.b.length);
    const em = clamp(
        Math.min(
          (box.right - box.left) / (matrixWidths[0] + matrixWidths[1] + matrixWidths[2] + 2.6),
          (box.bottom - box.top) / (rowCount * 1.5 + 2.4 + (form.text ? 0.9 : 0)),
        ),
        9,
        form.frei ? 400 : 42 * screenScale(),
      ),
      headerHeight = form.text ? 0.9 * em : 0;
    let left =
      (box.left + box.right) / 2 -
      ((matrixWidths[0] + matrixWidths[1] + matrixWidths[2] + 2.6) * em) / 2;
    const middleY = box.top + headerHeight + (box.bottom - box.top - headerHeight - 2 * em) / 2,
      lineY = box.bottom - 0.95 * em;
    if (form.text) {
      const label = addText(group, form.text, 'klein');
      positionText(label, left, box.top + 0.33 * em, 0.66 * em, 'start', box.right - left);
      await writeText(label, isInstant, 260);
    }
    const places = labels.map((matrix, matrixIndex) => {
      const start = left;
      let x = left + padding * em;
      const xs = columnWidths[matrixIndex].map(width => {
        const center = x + (width * em) / 2;
        x += (width + gap) * em;
        return center;
      });
      left += (matrixWidths[matrixIndex] + 1.3) * em;
      return {
        left: start,
        right: start + matrixWidths[matrixIndex] * em,
        xs,
        y: i => middleY + (i - (matrix.length - 1) / 2) * 1.5 * em,
        height: (matrix.length * 1.5 + 0.25) * em,
      };
    });
    const drawBrackets = async place => {
      const hook = 0.26 * em,
        top = middleY - place.height / 2,
        bottom = middleY + place.height / 2;
      await drawStroke(
        group,
        `M${place.left + hook},${top}L${place.left + 1},${top + 1}L${place.left},${bottom - 1}L${place.left + hook + 1},${bottom}`,
        isInstant,
        130,
        'fein',
      );
      await drawStroke(
        group,
        `M${place.right - hook},${top}L${place.right - 1},${top + 1}L${place.right},${bottom - 1}L${place.right - hook - 1},${bottom}`,
        isInstant,
        130,
        'fein',
      );
    };
    const drawSign = async (sign, index) => {
      const label = addText(group, sign);
      positionText(label, places[index].right + 0.65 * em, middleY, em);
      await writeText(label, isInstant, 70);
    };
    for (const matrixIndex of [0, 1]) {
      for (const [i, row] of labels[matrixIndex].entries())
        for (const [column, label] of row.entries()) {
          positionText(label, places[matrixIndex].xs[column], places[matrixIndex].y(i), em);
          await writeText(label, isInstant, 38);
        }
      await drawBrackets(places[matrixIndex]);
      await drawSign(matrixIndex ? '=' : '·', matrixIndex);
    }
    await drawBrackets(places[2]);
    const addMarker = color =>
        addSvg('rect', { class: 'marke ' + color, rx: 0.3 * em, opacity: 0 }, markers),
      rowMarker = addMarker(''),
      columnMarker = addMarker('blau'),
      resultMarker = addMarker('mint');
    const setAttributes = (marker, values) => {
        for (const [name, value] of Object.entries(values)) marker.setAttribute(name, value);
      },
      between = (from, to, share) =>
        Object.fromEntries(
          Object.keys(to).map(key => [
            key,
            from ? from[key] + (to[key] - from[key]) * share : to[key],
          ]),
        );
    const steps = form.c.length * form.c[0].length,
      duration = clamp(6400 / steps, 420, 1500);
    let before = null,
      step = 0;
    for (let i = 0; i < form.c.length; i++)
      for (let column = 0; column < form.c[0].length; column++, step++) {
        const stepMs = duration * (step === 0 && steps > 2 ? 1.5 : 1),
          markerWidth = (index, column) => columnWidths[index][column] * em + 0.5 * em;
        const rowBox = {
          x: places[0].left + 0.34 * em,
          y: places[0].y(i) - 0.66 * em,
          width: places[0].right - places[0].left - 0.68 * em,
          height: 1.32 * em,
        };
        const columnBox = {
          x: places[1].xs[column] - markerWidth(1, column) / 2,
          y: places[1].y(0) - 0.66 * em,
          width: markerWidth(1, column),
          height: places[1].y(form.b.length - 1) - places[1].y(0) + 1.32 * em,
        };
        const resultBox = {
          x: places[2].xs[column] - markerWidth(2, column) / 2,
          y: places[2].y(i) - 0.66 * em,
          width: markerWidth(2, column),
          height: 1.32 * em,
        };
        for (const marker of [rowMarker, columnMarker, resultMarker])
          marker.setAttribute('opacity', 1);
        const old = before;
        before = [rowBox, columnBox, resultBox];
        await runProgress(old ? stepMs * 0.2 : 1, isInstant, progress => {
          const eased = 1 - (1 - progress) ** 3;
          setAttributes(rowMarker, between(old && old[0], rowBox, eased));
          setAttributes(columnMarker, between(old && old[1], columnBox, eased));
          setAttributes(resultMarker, between(old && old[2], resultBox, eased));
        });
        const line = addSvg('text', { 'font-size': 40 }, group),
          addPart = (text, className = '') => {
            const span = addSvg('tspan', { class: className }, line);
            span.textContent = text;
          };
        form.b.forEach((_, term) => {
          if (term) addPart(' + ');
          addPart(texts[0][i][term], 't-gelb');
          addPart(' · ');
          addPart(
            texts[1][term][column].startsWith('−')
              ? `(${texts[1][term][column]})`
              : texts[1][term][column],
            't-blau',
          );
        });
        addPart(' = ');
        addPart(texts[2][i][column], 't-mint');
        const lineEm = Math.min(em * 0.82, (box.right - box.left) / textWidth(line)),
          lineWidth = textWidth(line) * lineEm,
          resultWidth = textWidth(labels[2][i][column]) * lineEm,
          from = [(box.left + box.right) / 2 + lineWidth / 2 - resultWidth / 2, lineY];
        positionText(line, (box.left + box.right) / 2, lineY, lineEm);
        line.style.clipPath = 'inset(-40% 110% -40% -10%)';
        await writeText(line, isInstant, stepMs * 0.36);
        const label = labels[2][i][column];
        label.classList.add('t-mint');
        label.style.clipPath = 'none';
        await runProgress(stepMs * 0.3, isInstant, progress => {
          // In a bow to its place.
          const eased = progress < 0.5 ? 4 * progress ** 3 : 1 - (-2 * progress + 2) ** 3 / 2,
            x = from[0] + (places[2].xs[column] - from[0]) * eased,
            y = from[1] + (places[2].y(i) - from[1]) * eased - Math.sin(eased * Math.PI) * em * 0.7;
          positionText(label, x, y, lineEm + (em - lineEm) * eased);
          if (!isInstant()) flyTo(x + 40, y + 40);
        });
        await runProgress(stepMs * 0.14, isInstant, () => {});
        if (step < steps - 1) line.remove();
      }
    for (const marker of [rowMarker, columnMarker, resultMarker]) {
      marker.style.transition = 'opacity .3s';
      marker.style.opacity = 0;
    }
  },
  async graph(group, form, isInstant) {
    const box = formBox(form),
      marks = form.marken || [],
      [emWidth, emHeight] = form.m || [24, 16.5],
      scale = form.gr
        ? form.gr / devicePixelRatio / 20
        : clamp(
            Math.min((box.right - box.left) / emWidth, (box.bottom - box.top) / emHeight) / 20,
            form.frei ? 0.5 : 1,
            2.4 * screenScale(),
          ),
      largeEm = 16 * scale,
      smallEm = 14 * scale;
    group.spots = {};
    if (form.lineal) return drawRuler(group, form, isInstant, box, scale);
    // Range: the curve fills its box. Zero belongs to it if it is not far away.
    const allPoints = [
        ...form.kurven.flatMap(curve => curve.stuecke.flat()),
        ...marks.map(mark => [mark.x, mark.y]),
      ],
      hasLooseDots = form.kurven.some(curve => curve.punkte && !curve.linie),
      rangeOf = i => {
        const values = allPoints.map(point => point[i]);
        let min = Math.min(...values),
          max = Math.max(...values);
        if (max - min < Math.abs(max) * 1e-6 + 1e-9) {
          min -= 0.5;
          max += 0.5;
        }
        return [min, max];
      };
    let [minX, maxX] = rangeOf(0),
      [minY, maxY] = rangeOf(1);
    if (minY > 0 && minY < 0.5 * maxY) minY = 0;
    else if (maxY < 0 && maxY > 0.5 * minY) maxY = 0;
    else if (minY) minY -= 0.06 * (maxY - minY);
    if (maxY && minY < 0) maxY += 0.04 * (maxY - minY);
    if (hasLooseDots) {
      const extra = 0.03 * (maxX - minX);
      if (minX) minX -= extra;
      maxX += extra;
      maxY += 0.05 * (maxY - minY);
    }
    const xAxisValue = clamp(0, minY, maxY),
      yAxisValue = clamp(0, minX, maxX),
      isAtSide = yAxisValue - minX < 0.04 * (maxX - minX),
      isAtBottom = xAxisValue - minY < 0.04 * (maxY - minY);
    // Which values go to the axes: those of the marks, otherwise a few round ones.
    const formatNumber = value => {
        const text = String(+(+value).toPrecision(4)).replace('-', '−');
        return /^−?\d{5,}/.test(text) ? text.replace(/\B(?=(\d{3})+(?!\d))/g, '’') : text;
      },
      mentions = (text, value) =>
        (
          String(text)
            .replace(/(\d)[’'](?=\d{3})/g, '$1')
            .replace(/−/g, '-')
            .match(/-?\d+(?:[.,]\d+)?/g) || []
        ).some(
          found => Math.abs(+found.replace(',', '.') - value) <= 0.06 * Math.abs(value) + 1e-9,
        );
    const roundValues = (from, to, count) => {
      const rawStep = (to - from) / count,
        power = 10 ** Math.floor(Math.log10(rawStep)),
        mantissa = rawStep / power,
        step = power * (mantissa < 1.5 ? 1 : mantissa < 3.5 ? 2 : mantissa < 7.5 ? 5 : 10),
        result = [];
      for (
        let i = Math.ceil(from / step - 1e-9);
        i * step <= to + 1e-9 * step && result.length < 9;
        i++
      )
        result.push(+(i * step).toPrecision(12));
      return result;
    };
    const markTexts = marks.map(mark => {
        const match = /^\s*(-?[\d.,’]+)\s*[:=]\s*(\S.*)$/.exec(mark.text || '');
        return match && mentions(match[1], mark.x) ? match[2] : mark.text || '';
      }),
      spanX = maxX - minX; // "50: 12 m": the 50 is on the axis already
    let xs = [
      ...new Set(
        marks
          .filter(
            (mark, i) => !(Math.abs(mark.y - xAxisValue) < 1e-9 && mentions(markTexts[i], mark.x)),
          )
          .map(mark => mark.x),
      ),
    ].sort((a, b) => a - b);
    const hasMarks = marks.length > 0;
    if (hasMarks) {
      const rounded = roundValues(minX, maxX, 4),
        isRound = value => rounded.some(candidate => Math.abs(candidate - value) < 1e-6 * spanX);
      if (!marks.some(mark => mark.x > maxX - 0.14 * spanX) && isRound(maxX))
        xs.push(+maxX.toPrecision(6));
      if (
        Math.abs(minX) > 1e-9 &&
        !marks.some(mark => mark.x < minX + 0.14 * spanX) &&
        !hasLooseDots &&
        isRound(minX)
      )
        xs.unshift(+minX.toPrecision(6));
    } else
      xs = roundValues(minX, maxX, clamp((box.right - box.left) / (95 * scale), 2, 6)).filter(
        value => value !== yAxisValue || isAtSide,
      );
    const ys = marks.length
      ? [
          ...new Set(
            marks
              .filter(
                (mark, i) =>
                  Math.abs(mark.y - xAxisValue) > 1e-9 && !mentions(markTexts[i], mark.y),
              )
              .map(mark => mark.y),
          ),
        ].slice(0, 4)
      : roundValues(
          minY,
          maxY,
          isAtSide ? clamp((box.bottom - box.top) / (90 * scale), 2, 5) : 2,
        ).filter(value => value !== xAxisValue);
    // Margins: just as much as the numbers need.
    const widthOfText = (text, em) => String(text).length * 0.56 * em,
      unit = form.x_name && form.x_name.length <= 8 && xs.length ? form.x_name : '',
      hasNameBelow = form.x_name && !unit,
      headerHeight = form.text ? (form.haupt ? 34 : 24) * scale : 0,
      nameHeight = form.y_name ? 21 * scale : 0;
    const isFlat =
      marks.some(mark => mark.text && mark.y > maxY - 0.1 * (maxY - minY)) &&
      box.bottom - box.top < 0.62 * (box.right - box.left); // then the name of the highest point stands above it
    const left =
        box.left +
        (isAtSide && ys.length
          ? Math.max(...ys.map(value => widthOfText(formatNumber(value), smallEm))) + 0.7 * smallEm
          : 2),
      top = box.top + headerHeight + nameHeight + (isFlat ? 23 : 7) * scale,
      bottom = box.bottom - (isAtBottom ? (hasNameBelow ? 3.1 : 1.85) * smallEm : 6 * scale),
      lastValue = xs.at(-1),
      overhang =
        lastValue === undefined
          ? 0
          : widthOfText(formatNumber(lastValue), smallEm) / 2 +
            (unit ? widthOfText(unit, smallEm) + 0.35 * smallEm : 0);
    let right = box.right - 7 * scale;
    if (lastValue !== undefined)
      right = Math.min(
        right,
        left +
          Math.max(
            (box.right - left - overhang) / Math.max((lastValue - minX) / spanX, 0.2),
            0.7 * (right - left),
          ),
      );
    const toX = x => left + ((x - minX) / spanX) * (right - left),
      toY = y => bottom - ((y - minY) / (maxY - minY)) * (bottom - top),
      xAxisY = toY(xAxisValue),
      yAxisX = toX(yAxisValue);
    if (form.text) {
      const label = addText(group, form.text, form.haupt ? 'titel' : 'klein'),
        em = form.haupt ? 24 * scale : smallEm * 1.04;
      positionText(
        label,
        box.left,
        box.top + (form.haupt ? 13 : 8) * scale,
        em,
        'start',
        box.right - box.left,
      );
      await writeText(label, isInstant, 220);
    }
    if (form.y_name) {
      const label = addText(group, form.y_name, 'klein');
      positionText(
        label,
        isAtSide
          ? box.left
          : clamp(yAxisX - widthOfText(form.y_name, smallEm) / 2, box.left, box.right),
        box.top + headerHeight + 8 * scale,
        smallEm,
        'start',
        box.right - box.left,
      );
      await writeText(label, isInstant, 90);
    }
    const background = addSvg('g', {}, group),
      curveGroups = [],
      taken = [],
      isFree = (x, y, width, height) =>
        !taken.some(
          other =>
            Math.abs(other[0] - x) < (other[2] + width) / 2 + 4 &&
            Math.abs(other[1] - y) < (other[3] + height) / 2,
        );
    await drawStroke(
      background,
      `M${yAxisX},${top - 5 * scale}V${isAtBottom ? xAxisY : bottom}`,
      isInstant,
      180,
      'achse',
    );
    await drawStroke(
      background,
      `M${left},${xAxisY}H${Math.min(right + 12 * scale, box.right)}`,
      isInstant,
      200,
      'achse',
    );
    if (!marks.length)
      for (const value of ys)
        addSvg('path', { class: 'haar', d: `M${left},${toY(value)}H${right}` }, background);
    // Curves: the first one is the idea, it is mint. What stands next to it for comparison steps
    // back, unless Claude gave it a colour.
    const curveLines = form.kurven.map(curve =>
        curve.stuecke.map(segment => segment.map(([x, y]) => [toX(x), toY(y)])),
      ),
      allPixels = curveLines.flat(2),
      classes = form.kurven.map(
        (curve, i) =>
          curve.farbe ||
          (i === 0
            ? form.farbe || 'mint'
            : isClassic()
              ? ['mint', 'gelb', 'blau', 'rot'][i % 4]
              : i === 3
                ? 'gelb'
                : 'neben'),
      ),
      reasonGroup = addSvg('g', {}, group);
    for (const [i, curve] of form.kurven.entries()) {
      const curveGroup = addSvg('g', { class: 'f-' + classes[i] }, group),
        segments = curveLines[i],
        points = segments.flat();
      if (curve.flaeche)
        for (const segment of segments) {
          const fill = addSvg(
            'path',
            {
              class: 'grund kraeftig',
              d: `${segment.length > 2 ? smoothOpen(segment) : `M${segment[0]}L${segment[1]}`}L${segment.at(-1)[0]},${xAxisY}L${segment[0][0]},${xAxisY}Z`,
            },
            curveGroup,
          );
          if (!reducedMotion && !isInstant())
            fill.animate([{ opacity: 0 }, { opacity: 0, offset: 0.5 }, {}], { duration: 1100 });
        }
      if (curve.linie)
        for (const segment of segments)
          await drawStroke(
            curveGroup,
            segment.length > 2 && !curve.punkte ? smoothOpen(segment) : 'M' + segment.join('L'),
            isInstant,
            (650 * segment.length) / points.length,
            i === 2 && classes[i] === 'neben' ? 'gestrichelt' : '',
          );
      if (curve.punkte)
        for (const [x, y] of points) {
          const dot = dotOnLine(
            curveGroup,
            x,
            y,
            (points.length > 40 ? 2.6 : points.length > 8 ? 3.6 : 4.8) * scale,
          );
          if (points.length > 8) dot.setAttribute('class', 'scheibe');
          leadPen(x, y, isInstant);
          await runProgress(clamp(500 / points.length, 8, 60), isInstant, () => {});
        }
      curveGroups.push(curveGroup);
    }
    // Marks: a dot on the line, its name next to it, a fine plumb line to the axis and its value
    // there.
    const markPoints = marks.map(mark => [toX(mark.x), toY(mark.y)]),
      numberGroup = addSvg('g', {}, group),
      labelGroup = addSvg('g', {}, group),
      slopeAt = ([x, y]) => {
        const near = allPixels.filter(
          point =>
            Math.abs(point[0] - x) < 0.12 * (right - left) &&
            Math.abs(point[1] - y) < 0.3 * (bottom - top),
        );
        if (near.length < 2) return 0;
        const leftmost = near.reduce((best, point) => (point[0] < best[0] ? point : best)),
          rightmost = near.reduce((best, point) => (point[0] > best[0] ? point : best));
        return Math.sign(leftmost[1] - rightmost[1]);
      };
    // All names together before the first one is written: each wants to be close to its point or
    // its line, none across a line, and none so close to another that both are taken for one or it
    // is counted to the wrong line.
    const denseLines = curveLines
      .map((segments, i) =>
        form.kurven[i].linie
          ? segments.flatMap(segment =>
              segment.flatMap(([fromX, fromY], index) => {
                const [toX, toY] = segment[index + 1] || [fromX, fromY],
                  parts = Math.max(
                    1,
                    Math.ceil(Math.hypot(toX - fromX, toY - fromY) / (8 * scale)),
                  );
                return Array.from({ length: parts }, (_, j) => [
                  fromX + ((toX - fromX) * j) / parts,
                  fromY + ((toY - fromY) * j) / parts,
                ]);
              }),
            )
          : segments.flat(),
      )
      .map(points => Float64Array.from(points.flat()));
    const plumbLines = [
      ...markPoints
        .filter(([, y]) => Math.abs(y - xAxisY) > 8 * scale)
        .map(([x, y]) => [x, Math.min(y, xAxisY), x, Math.max(y, xAxisY)]),
      ...marks.flatMap((mark, i) =>
        ys.includes(mark.y) && Math.abs(markPoints[i][0] - yAxisX) > 8 * scale
          ? [
              [
                Math.min(markPoints[i][0], yAxisX),
                markPoints[i][1],
                Math.max(markPoints[i][0], yAxisX),
                markPoints[i][1],
              ],
            ]
          : [],
      ),
    ];
    const numberBoxes = [
      ...xs.map(value => [
        clamp(toX(value), box.left, box.right),
        xAxisY + (isAtBottom || xAxisY + 1.5 * smallEm < box.bottom ? 1.05 : -0.95) * smallEm,
        widthOfText(formatNumber(value), smallEm) +
          (value === lastValue && unit ? 2 * widthOfText(unit, smallEm) : 0),
        smallEm,
      ]),
      ...ys.map(value => [
        yAxisX - 0.6 * smallEm - widthOfText(formatNumber(value), smallEm) / 2,
        toY(value),
        widthOfText(formatNumber(value), smallEm),
        smallEm,
      ]),
    ];
    const placedNames = [],
      distanceTo = (spot, [x, y]) =>
        Math.hypot(
          Math.max(Math.abs(x - spot.x) - spot.width / 2, 0),
          Math.max(Math.abs(y - spot.y) - spot.height / 2, 0),
        );
    const linesNear = spot => {
      // [how many points of a line lie below the name, how far it is to every line]: asked a
      // thousand times while a corner is dragged, which is why it is so plain.
      let hits = 0;
      const distances = denseLines.map(points => {
        let nearest = 1e12;
        for (let j = 0; j < points.length; j += 2) {
          const spanX = Math.max(Math.abs(points[j] - spot.x) - spot.width / 2, 0),
            dy = Math.max(Math.abs(points[j + 1] - spot.y) - spot.height / 2, 0),
            squared = spanX * spanX + dy * dy;
          if (squared < nearest) nearest = squared;
          if (spanX < 3 && dy < 1) hits++;
        }
        return Math.sqrt(nearest);
      });
      return [hits, distances];
    };
    const addName = (label, em, height, anchors, directions, ownPoint, ownLine, lead = 0) => {
      // lead: this much space in front for a piece of its line. anchors, directions: both in order
      // of preference.
      const width = textWidth(label) * em + lead,
        name = { label, em, width, height, lead, choices: [] };
      let lowest = Infinity;
      for (const [anchorRank, [anchorX, anchorY]] of anchors.entries())
        for (const reach of [1, 1.6, 2.3, 3.2])
          for (const [directionRank, [spanX, dy]] of directions.entries()) {
            const wantedX = anchorX + spanX * (width / 2 + 0.62 * height * reach),
              wantedY = anchorY + dy * height * 0.95 * reach,
              spot = {
                x: clamp(
                  wantedX,
                  box.left + width / 2,
                  Math.max(box.right - width / 2, box.left + width / 2),
                ),
                y: clamp(
                  wantedY,
                  box.top + headerHeight + nameHeight + height / 2,
                  box.bottom - height / 2,
                ),
                width,
                height,
              };
            const crosses = (line, top, right, bottom) =>
              right > spot.x - width / 2 - 2 &&
              line < spot.x + width / 2 + 2 &&
              bottom > spot.y - height * 0.45 &&
              top < spot.y + height * 0.45;
            let cost =
              anchorRank * 0.8 +
              directionRank * 0.12 +
              (reach - 1) * 2.5 +
              (Math.hypot(spot.x - wantedX, spot.y - wantedY) / em) * 0.5 +
              5 * plumbLines.filter(line => crosses(...line)).length +
              (Math.abs(spot.y - xAxisY) < height * 0.7 ? 9 : 0) +
              (isAtBottom && spot.y > xAxisY ? 25 : 0) +
              (Math.abs(spot.x - yAxisX) < width / 2 + 4 ? 9 : 0) +
              25 * markPoints.filter(point => distanceTo(spot, point) < 5 * scale).length +
              40 *
                numberBoxes.filter(
                  number =>
                    Math.abs(number[0] - spot.x) < (number[2] + width) / 2 + 3 &&
                    Math.abs(number[1] - spot.y) < (number[3] + height) / 2,
                ).length;
            if (cost > lowest + 45) continue;
            const [hits, distances] = linesNear(spot),
              ownDistance = ownPoint ? distanceTo(spot, ownPoint) : distances[ownLine],
              foreignDistance = Math.min(
                ...(ownPoint
                  ? markPoints
                      .filter(point => point !== ownPoint)
                      .map(point => distanceTo(spot, point))
                  : distances.filter((_, i) => i !== ownLine)),
                1e9,
              ),
              isAmbiguous = foreignDistance < ownDistance * 1.15 + 2 * scale;
            cost +=
              6 * hits +
              (!ownPoint && Math.min(ownDistance, foreignDistance) < 3 * scale ? 4 : 0) +
              6 * Math.max(0, ownDistance / height - 0.9) +
              (lead ? 0 : isAmbiguous ? 22 : foreignDistance < ownDistance * 1.8 ? 5 : 0);
            lowest = Math.min(lowest, cost);
            name.choices.push({ ...spot, isAmbiguous, cost });
          }
      name.choices = name.choices.sort((a, width) => a.cost - width.cost).slice(0, 36);
      placedNames.push(name);
      return name;
    };
    const crowdingCost = (first, second) => {
      const spanX = Math.abs(first.x - second.x) - (first.width + second.width) / 2,
        dy = Math.abs(first.y - second.y) - (first.height + second.height) / 2;
      return spanX < 3 && dy < 0
        ? 40
        : (spanX < 0 && dy < 0.45 * first.height) ||
            (dy < -0.4 * first.height && spanX < 1.1 * first.height)
          ? 8
          : 0;
    };
    const distribute = () => {
      let bestSoFar = null;
      for (const order of [placedNames, [...placedNames].reverse()]) {
        // First one after the other, then whoever could stand better moves; once from the front,
        // once from the back.
        const spots = new Map(),
          costOf = (name, choice) => {
            let sum = choice.cost;
            for (const [other, spot] of spots)
              if (other !== name) sum += crowdingCost(choice, spot);
            return sum;
          },
          bestChoice = name =>
            name.choices.reduce(
              (best, choice) => {
                const cost = costOf(name, choice);
                return cost < best.cost - 1e-9 ? { cost, choice } : best;
              },
              { cost: Infinity, choice: name.choices[0] },
            ).choice;
        for (const name of order) spots.set(name, bestChoice(name));
        for (let i = 0, hasChanged = true; i < 6 && hasChanged; i++) {
          hasChanged = false;
          for (const name of order) {
            const choice = bestChoice(name);
            if (choice !== spots.get(name)) {
              spots.set(name, choice);
              hasChanged = true;
            }
          }
        }
        const total = placedNames.reduce((sum, name) => sum + costOf(name, spots.get(name)), 0);
        if (!bestSoFar || total < bestSoFar.total - 1e-9) bestSoFar = { total, spots };
      }
      for (const [name, spot] of bestSoFar.spots) name.spot = spot;
    };
    const addAxisNumber = async value => {
      // Below the axis, the last one with its unit.
      const text = formatNumber(value),
        width = widthOfText(text, smallEm),
        x = clamp(toX(value), box.left + width / 2, box.right - width / 2),
        isBelow = isAtBottom || xAxisY + 1.5 * smallEm < box.bottom,
        y = xAxisY + (isBelow ? 1.05 : -0.95) * smallEm,
        hasUnit =
          value === lastValue &&
          unit &&
          x + width / 2 + 0.35 * smallEm + widthOfText(unit, smallEm) < box.right + 0.8 * smallEm;
      if (
        !isFree(x, y, width * 0.9, smallEm) ||
        (!isAtSide && Math.abs(x - yAxisX) < width / 2 + 3)
      )
        return;
      taken.push([x, y, width, smallEm]);
      const numberLabel = addText(numberGroup, text, 'klein hof');
      positionText(numberLabel, x, y, smallEm);
      const labels = [numberLabel];
      if (hasUnit) {
        const unitLabel = addText(numberGroup, unit, 'klein'),
          unitWidth = textWidth(unitLabel) * smallEm,
          unitX = x + numberLabel.getComputedTextLength() / 2 + 0.3 * smallEm;
        positionText(unitLabel, unitX, y, smallEm, 'start');
        taken.push([unitX + unitWidth / 2, y, unitWidth, smallEm]);
        labels.push(unitLabel);
      }
      await writeTexts(labels, isInstant, 60);
    };
    const markNames = marks.map((mark, i) => {
      if (!markTexts[i]) return null;
      const slope = slopeAt(markPoints[i]);
      return addName(
        addText(labelGroup, markTexts[i], 'hof fest'),
        largeEm,
        1.15 * largeEm,
        [markPoints[i]],
        slope > 0
          ? [
              [-0.3, -1.15],
              [-1, -0.75],
              [-1, 0],
              [1, 0.8],
              [1, 0],
              [0, 1.2],
              [1, -0.8],
            ]
          : slope < 0
            ? [
                [0.3, -1.15],
                [1, -0.75],
                [1, 0],
                [-1, 0.8],
                [-1, 0],
                [0, 1.2],
                [-1, -0.8],
              ]
            : [
                [0, -1.2],
                [0, 1.2],
                [-1, -0.7],
                [1, -0.7],
                [1, 0.8],
                [-1, 0.8],
              ],
        markPoints[i],
      );
    });
    const curveTexts = form.kurven.map((curve, i) =>
        curve.text
          ? addText(
              addSvg('g', { class: curveGroups[i].getAttribute('class') }, labelGroup),
              curve.text,
              'bunt hof fest',
            )
          : null,
      ),
      addCurveName = (label, i, lead) => {
        if (!label) return null;
        const points = curveLines[i].flat(),
          em = classes[i] === 'neben' ? smallEm * 1.04 : largeEm;
        return addName(
          label,
          em,
          1.2 * em,
          [0.97, 0.86, 0.74, 0.6, 0.45, 0.3, 0.16, 0.04].map(
            share => points[Math.round((points.length - 1) * share)],
          ),
          [
            [-1, -0.1],
            [-1, -1],
            [1, -1],
            [1, 0.9],
            [-1, 0.9],
            [0, -1.3],
            [0, 1.3],
          ],
          null,
          i,
          lead,
        );
      };
    const curveNames = curveTexts.map((label, i) => addCurveName(label, i, 0));
    if (placedNames.length) distribute();
    // If one is closer to a foreign line than to its own, because all run together there, and its
    // colour does not give it away: then a piece of its line stands in front of it, solid or
    // dashed.
    for (let round = 0; round < 3; round++) {
      const ambiguous = curveNames
        .map((name, i) =>
          name && !name.lead && name.spot.isAmbiguous && classes[i] === 'neben' ? i : -1,
        )
        .filter(i => i >= 0);
      if (!ambiguous.length) break;
      for (const i of ambiguous) {
        placedNames.splice(placedNames.indexOf(curveNames[i]), 1);
        curveNames[i] = addCurveName(curveNames[i].label, i, 31);
      }
      distribute();
    }
    for (const { spot } of placedNames) taken.push([spot.x, spot.y, spot.width, spot.height]);
    if (unit && lastValue !== undefined) await addAxisNumber(lastValue);
    for (const [i, mark] of marks.entries()) {
      const [x, y] = markPoints[i],
        nearest = curveLines
          .map((segments, index) => [
            Math.min(
              ...segments.flat().map(([pointX, pointY]) => Math.hypot(pointX - x, pointY - y)),
            ),
            index,
          ])
          .sort((a, b) => a[0] - b[0])[0],
        markGroup = addSvg(
          'g',
          {
            class:
              'f-' +
              (nearest && nearest[0] < 14 * scale && classes[nearest[1]] !== 'neben'
                ? classes[nearest[1]]
                : 'mint'),
          },
          labelGroup,
        );
      rememberSpot(group, `m${i + 1}`, x - 9 * scale, y - 9 * scale, x + 9 * scale, y + 9 * scale);
      if (Math.abs(y - xAxisY) > 8 * scale)
        await drawStroke(background, `M${x},${y}V${xAxisY}`, isInstant, 60, 'lot');
      if (ys.includes(mark.y) && Math.abs(x - yAxisX) > 8 * scale)
        await drawStroke(background, `M${x},${y}H${yAxisX}`, isInstant, 60, 'lot');
      dotOnLine(markGroup, x, y, 5.5 * scale);
      if (!isInstant()) flyTo(x + 40, y + 40);
      if (xs.includes(mark.x)) await addAxisNumber(mark.x);
      if (markNames[i]) {
        const { label, spot } = markNames[i];
        labelGroup.append(label);
        positionText(label, spot.x, spot.y, largeEm, 'middle', box.right - box.left);
        await writeText(label, isInstant, 160);
      }
    }
    for (const value of xs)
      if (
        (!marks.some(mark => mark.x === value) && value !== lastValue) ||
        (value === lastValue && !unit)
      )
        await addAxisNumber(value);
    for (const value of ys) {
      const text = formatNumber(value),
        width = widthOfText(text, smallEm),
        y = toY(value),
        sides = [yAxisX - width - 0.7 * smallEm > box.left - 2, false],
        sideX = onLeft =>
          onLeft ? yAxisX - 0.6 * smallEm - width / 2 : yAxisX + 0.6 * smallEm + width / 2,
        isLeft = sides.find(
          side =>
            !markPoints.some(
              point => distanceTo({ x: sideX(side), y, width, height: smallEm }, point) < 7 * scale,
            ),
        ),
        x = sideX(isLeft);
      if (isLeft === undefined || !isFree(x, y, width, smallEm)) continue; // never on one of the points
      taken.push([x, y, width, smallEm]);
      const numberLabel = addText(numberGroup, text, 'klein hof');
      positionText(
        numberLabel,
        isLeft ? yAxisX - 0.6 * smallEm : yAxisX + 0.6 * smallEm,
        y,
        smallEm,
        isLeft ? 'end' : 'start',
      );
      await writeText(numberLabel, isInstant, 50);
    }
    if (hasNameBelow) {
      const label = addText(numberGroup, form.x_name, 'klein'),
        width = widthOfText(form.x_name, smallEm),
        y = isAtBottom ? xAxisY + 2.35 * smallEm : box.bottom - 0.6 * smallEm;
      positionText(
        label,
        Math.min(box.right, right + 12 * scale),
        y,
        smallEm,
        'end',
        (right - left) * 0.8,
      );
      taken.push([box.right - width / 2, y, width, smallEm]);
      await writeText(label, isInstant, 90);
    }
    for (const [i, name] of curveNames.entries())
      if (name) {
        const nameGroup = name.label.parentNode;
        labelGroup.append(nameGroup);
        if (name.lead) {
          const path = `M${name.spot.x - name.width / 2},${name.spot.y}h23`;
          addSvg('path', { class: 'hof', d: path, fill: 'none' }, nameGroup);
          addSvg(
            'path',
            { class: 's muster' + (i === 2 ? ' gestrichelt' : ''), d: path },
            nameGroup,
          );
        }
        positionText(name.label, name.spot.x + name.lead / 2, name.spot.y, name.em);
        await writeText(name.label, isInstant, 160);
      }
    await drawSquares(reasonGroup, form, isInstant, {
      marks,
      markTexts,
      toX,
      toY,
      left,
      top,
      right,
      bottom,
      scale,
      smallEm,
      allPixels,
      taken,
      y0: minY,
    });
  },
};
// If a line stands for a path that cannot rise to a curve because there is no space: it lies flat,
// and every mark sits as far to the right as its value is large.
async function drawRuler(group, form, isInstant, box, scale) {
  const largeEm = 16 * scale,
    smallEm = 14 * scale,
    color = form.kurven[0].farbe || form.farbe || 'mint',
    marks = form.marken
      .map((mark, i) => ({ ...mark, number: i + 1 }))
      .sort((first, second) => first.y - second.y),
    values = [
      ...form.kurven[0].stuecke.flat().map(point => point[1]),
      ...marks.map(mark => mark.y),
    ],
    min = Math.min(0, ...values),
    max = Math.max(...values),
    headerHeight = form.text ? (form.haupt ? 34 : 24) * scale : 0;
  if (form.text) {
    const label = addText(group, form.text, form.haupt ? 'titel' : 'klein');
    positionText(
      label,
      box.left,
      box.top + (form.haupt ? 13 : 8) * scale,
      form.haupt ? 24 * scale : smallEm * 1.04,
      'start',
      box.right - box.left,
    );
    await writeText(label, isInstant, 200);
  }
  const y = Math.min(
      box.top +
        headerHeight +
        34 * scale +
        Math.max(box.bottom - box.top - headerHeight - 92 * scale, 0) * 0.6,
      box.bottom - 1.9 * smallEm,
    ),
    left = box.left + 1,
    right = box.right - 8 * scale,
    toX = value => left + ((value - min) / (max - min || 1)) * (right - left),
    lineGroup = addSvg('g', { class: 'f-' + color }, group),
    last = marks.at(-1),
    unit = form.x_name && form.x_name.length <= 8 ? ' ' + form.x_name : '';
  await drawStroke(lineGroup, `M${left},${y}H${right}`, isInstant, 420);
  for (const mark of marks) {
    const x = toX(mark.y),
      isRight = mark === last && x > box.right - 60 * scale,
      name = (/^\s*-?[\d.,’]+\s*[:=]\s*(\S.*)$/.exec(mark.text) || [0, mark.text])[1],
      valueText = String(+(+mark.x).toPrecision(4));
    rememberSpot(
      group,
      `m${mark.number}`,
      x - 9 * scale,
      y - 9 * scale,
      x + 9 * scale,
      y + 9 * scale,
    );
    dotOnLine(lineGroup, x, y, 5.5 * scale);
    leadPen(x, y, isInstant);
    const label = addText(group, name, 'fest'),
      valueLabel = addText(group, valueText + (mark === last ? unit : ''), 'klein'),
      insideX = (label, em) => Math.max(x, box.left + (textWidth(label) * em) / 2);
    positionText(
      label,
      isRight ? box.right : insideX(label, largeEm),
      y - 1.3 * largeEm,
      largeEm,
      isRight ? 'end' : 'middle',
    );
    positionText(
      valueLabel,
      isRight ? box.right : insideX(valueLabel, smallEm),
      y + 1.45 * smallEm,
      smallEm,
      isRight ? 'end' : 'middle',
    );
    await writeTexts([label, valueLabel], isInstant, 140);
  }
}
// The why as a small second picture: if something grows exactly with the square, the squares lie
// next to the curve. Twice as far to the right, four little boxes instead of one. Only if it really
// is so and there is space.
async function drawSquares(
  group,
  form,
  isInstant,
  { marks, markTexts, toX, toY, left, top, right, bottom, scale, smallEm, allPixels, taken },
) {
  if (isClassic() || marks.length < 2 || !form.kurven[0].linie || form.kurven[0].punkte) return;
  const points = form.kurven[0].stuecke.flat().filter(point => point[0] > 0),
    factor = points.length ? points.at(-1)[1] / points.at(-1)[0] ** 2 : 0;
  if (
    !(factor > 0) ||
    form.kurven[0].stuecke.flat().some(point => point[0] < -1e-9) ||
    points.some(point => Math.abs(point[1] - factor * point[0] ** 2) > 0.01 * points.at(-1)[1])
  )
    return;
  const squares = marks
      .map((mark, i) => ({ ...mark, label: markTexts[i] }))
      .filter(
        mark => mark.x > 0 && Math.abs(mark.y - factor * mark.x ** 2) < 0.06 * factor * mark.x ** 2,
      )
      .sort((first, second) => first.x - second.x),
    multiples = squares.map(mark => mark.x / squares[0].x);
  if (
    squares.length < 2 ||
    squares.length > 4 ||
    multiples.at(-1) > 5 ||
    multiples.at(-1) < 1.9 ||
    multiples.some(multiple => Math.abs(multiple - Math.round(multiple)) > 0.02)
  )
    return;
  const largest = Math.round(multiples.at(-1)),
    valueText = /^[≈~]?\s*\d/.test(squares[0].label)
      ? squares[0].label
      : String(+(+squares[0].y).toPrecision(2)),
    startX = Math.max(left, toX(0)) + 26 * scale,
    startY = top + 2 * scale,
    fits = size => {
      const width = Math.max(largest * size, 84 * scale) + 10 * scale,
        height = largest * size + 1.9 * smallEm;
      return (
        startY + height < bottom - 20 * scale &&
        !allPixels.some(
          ([pointX, pointY]) => pointX < startX + width && pointY < startY + height,
        ) &&
        !taken.some(
          other =>
            other[0] - other[2] / 2 < startX + width &&
            other[1] - other[3] / 2 < startY + height &&
            other[0] + other[2] / 2 > startX - 4 &&
            other[1] + other[3] / 2 > startY - 4,
        )
      );
    };
  const size = [34, 31, 28, 25, 22, 19, 16].map(candidate => candidate * scale).find(fits);
  if (!size) return;
  const colorGroup = addSvg(
    'g',
    { class: 'f-' + (form.kurven[0].farbe || form.farbe || 'mint') },
    group,
  );
  for (const [i, multiple] of [...multiples].reverse().entries()) {
    const side = Math.round(multiple) * size,
      y = startY + largest * size - side,
      square = addSvg(
        'rect',
        {
          class: 'haeuschen',
          x: startX,
          y,
          width: side,
          height: side,
          'fill-opacity': i === multiples.length - 1 ? 0.5 : [0.1, 0.16, 0.24][i],
        },
        colorGroup,
      );
    if (!reducedMotion && !isInstant()) square.animate([{ opacity: 0 }, {}], { duration: 360 });
    if (i < multiples.length - 1)
      await drawStroke(
        colorGroup,
        `M${startX},${y}H${startX + side}V${startY + largest * size}`,
        isInstant,
        110,
        'fein2',
      );
  }
  const label = addText(group, '= ' + valueText, 'klein'),
    labelY = startY + largest * size + 1.25 * smallEm;
  addSvg(
    'rect',
    {
      class: 'haeuschen',
      x: startX,
      y: labelY - 0.36 * smallEm,
      width: 0.72 * smallEm,
      height: 0.72 * smallEm,
      'fill-opacity': 0.5,
    },
    colorGroup,
  );
  positionText(label, startX + 1.1 * smallEm, labelY, smallEm, 'start');
  await writeText(label, isInstant, 120);
}
function addBoard(area, isInstant) {
  // The board grows out of the drop, swings over briefly and stands.
  // Turning the page: if the old one is still there and just leaving, the new one takes its place.
  // If it grew out of the drop then as well, a dark rectangle would eat the old drawing for a
  // moment, and the window below would shine through next to it. The old ink fades on the new
  // board.
  const old = [...document.querySelectorAll('.brett.weg:not(.fremd)')].filter(element => {
      const box = element.dataset,
        width = Math.min(area.right, box.r) - Math.max(area.left, box.l),
        height = Math.min(area.bottom, box.u) - Math.max(area.top, box.o);
      return (
        width > 0 &&
        height > 0 &&
        width * height >
          0.5 *
            Math.min(
              (box.r - box.l) * (box.u - box.o),
              (area.right - area.left) * (area.bottom - area.top),
            )
      );
    }),
    oldBox = old.length ? old.at(-1).dataset : null;
  const board = document.createElement('div'),
    from = oldBox
      ? [+oldBox.l, +oldBox.o, oldBox.r - oldBox.l, oldBox.u - oldBox.o]
      : [figureAt.x - 34, figureAt.y - 24, 68, 58],
    to = [area.left, area.top, area.right - area.left, area.bottom - area.top];
  board.className = 'brett';
  board.restingSince = performance.now() + 520;
  drawings.before(board);
  Object.assign(board.dataset, { l: area.left, o: area.top, r: area.right, u: area.bottom });
  const setSize = share =>
    ['left', 'top', 'width', 'height'].forEach((name, i) => {
      board.style[name] =
        Math.max(from[i] + (to[i] - from[i]) * share, i > 1 ? 1 : -1e4).toFixed(1) + 'px';
    });
  setSize(reducedMotion || isInstant() ? 1 : 0);
  for (const element of old) element.remove();
  layerBoards();
  const done = runProgress(520, isInstant, progress =>
    setSize(
      progress < 1
        ? 1 - Math.exp(-7.5 * progress) * (Math.cos(8 * progress) + 0.75 * Math.sin(8 * progress))
        : 1,
    ),
  );
  return [board, done];
}
async function growBoard(board, area, isInstant) {
  // A standing board gets larger if what changed on it needs more space.
  const from = [+board.dataset.l, +board.dataset.o, +board.dataset.r, +board.dataset.u],
    to = [
      Math.min(from[0], Math.max(area.left - 16, 4)),
      Math.min(from[1], Math.max(area.top - 16, 4)),
      Math.max(from[2], Math.min(area.right + 16, innerWidth - 4)),
      Math.max(from[3], Math.min(area.bottom + 16, innerHeight - 4)),
    ];
  if (board.classList.contains('weg') || to.every((value, i) => Math.abs(value - from[i]) < 1))
    return;
  ['l', 'o', 'r', 'u'].forEach((name, i) => {
    board.dataset[name] = to[i];
  });
  await runProgress(260, isInstant, progress => {
    const eased = 1 - (1 - progress) ** 3,
      [left, top, right, bottom] = from.map((value, i) => value + (to[i] - value) * eased);
    Object.assign(board.style, {
      left: left + 'px',
      top: top + 'px',
      width: right - left + 'px',
      height: bottom - top + 'px',
    });
  });
}
// Moving a standing board: on request it glides, at the mouse it follows (bedienung.js). What is on
// it goes and grows along. Writing and lines are vectors and stay sharp, a 3D model draws itself
// anew at the new size.
// placement: where a drawing is now, measured from the place where it was made, [factor, dx, dy] in
// page pixels.
const ORIGINAL_PLACEMENT = [1, 0, 0],
  // first the first, then the second
  compose = (second, first) => [
    second[0] * first[0],
    second[0] * first[1] + second[1],
    second[0] * first[2] + second[2],
  ];
const elementsOn = board => drawnElements().filter(element => element.board === board);
// If something changes its place and would move right across what stays, it dives on the way: at
// the old place it fades, at the new one it is fully there again. Otherwise one would read two
// things on top of each other for a moment.
const dipOpacity = progress =>
    progress >= 1 ? 1 : 1 - 0.92 * Math.sin(Math.PI * Math.max(progress, 0)) ** 0.3,
  FAR_PX = 48;
const setFaded = (element, opacity) => {
  element.classList.toggle('taucht', opacity < 1);
  element.style.opacity = opacity < 1 ? opacity.toFixed(3) : '';
};
function setPlacement(element, placement) {
  element.placement = placement;
  if (element.parentNode === drawings) {
    element.setAttribute(
      'transform',
      `matrix(${placement[0]},0,0,${placement[0]},${placement[1]},${placement[2]})`,
    );
    return;
  }
  const x = parseFloat(element.style.left) || 0,
    y = parseFloat(element.style.top) || 0;
  element.style.transformOrigin = '0 0';
  // a label
  element.style.transform = `translate(${placement[1] + (placement[0] - 1) * x}px,${placement[2] + (placement[0] - 1) * y}px) scale(${placement[0]})`;
}
function setBoardBox(board, left, top, right, bottom) {
  Object.assign(board.style, {
    left: left + 'px',
    top: top + 'px',
    width: Math.max(right - left, 1) + 'px',
    height: Math.max(bottom - top, 1) + 'px',
  });
}
async function finishBoardMove(board) {
  // Arrived: sharpen what is a computed image, and put the sentence below it again.
  for (const group of elementsOn(board))
    if (group.model && group.placement && Math.abs(group.placement[0] - 1) > 0.01) {
      const placement = group.placement,
        hadNotes = group.form && group.form.notizen;
      await group.model.resizeTo(placement);
      if (group.form) group.form = toRealPixels(group.form, placement);
      if (hadNotes) updateNotes(group, group.form, formOrigin(group.form));
    }
  layerBoards();
  if (bubble.classList.contains('da')) placeBeside(bubble);
}
async function glideBoard(board, target, moves, replaced = new Map()) {
  // target: box of the board afterwards (null: in proportion); moves: drawing -> move; replaced:
  // drawing -> the same form in another version at its place.
  for (const [element, form] of replaced) await redrawForm(element, form);
  board.layout = null;
  const from = ['l', 'o', 'r', 'u'].map(name => +board.dataset[name]),
    to = [target.left, target.top, target.right, target.bottom],
    start = new Map(
      [...moves.keys()].map(element => [element, element.placement || ORIGINAL_PLACEMENT]),
    ),
    end = new Map(
      [...moves].map(([element, move]) => [element, compose(move, start.get(element))]),
    );
  if (
    to.every((value, i) => Math.abs(value - from[i]) < 1) &&
    [...end].every(([element, placement]) => {
      const startPlacement = start.get(element);
      return (
        Math.abs(placement[0] - startPlacement[0]) < 0.004 &&
        Math.hypot(placement[1] - startPlacement[1], placement[2] - startPlacement[2]) < 1
      );
    })
  )
    // everything is where it belongs already: what is added does not wait for it
    return replaced.size ? finishBoardMove(board) : undefined;
  bringToFront(board);
  ['l', 'o', 'r', 'u'].forEach((name, i) => {
    board.dataset[name] = to[i];
  });
  board.isGliding = true;
  onBoardSettled();
  // If everything moves together (the board travels or grows), it glides visibly. Only what changes
  // its place among the others dives.
  const stretch = from[2] - from[0] > 0 ? (to[2] - to[0]) / (from[2] - from[0]) : 1,
    crossing = new Set(
      reducedMotion
        ? []
        : [...end]
            .filter(([group, placement]) => {
              if (group.parentNode !== drawings) return false;
              const box = group.getBoundingClientRect(),
                startPlacement = start.get(group),
                x = (box.left - startPlacement[1]) / startPlacement[0],
                y = (box.top - startPlacement[2]) / startPlacement[0];
              return (
                Math.hypot(
                  placement[0] * x + placement[1] - (to[0] + (box.left - from[0]) * stretch),
                  placement[0] * y + placement[2] - (to[1] + (box.top - from[1]) * stretch),
                ) > FAR_PX
              );
            })
            .map(([group]) => group),
    );
  await runProgress(
    420,
    () => false,
    progress => {
      const eased = 1 - (1 - progress) ** 3,
        mix = (from, to) => from.map((value, i) => value + (to[i] - value) * eased);
      setBoardBox(board, ...mix(from, to));
      for (const [group, placement] of end) {
        setPlacement(group, mix(start.get(group), placement));
        if (crossing.has(group)) setFaded(group, dipOpacity(progress / 0.8));
      }
    },
  );
  board.restingSince = performance.now();
  board.isGliding = false;
  board.askedAt = 0;
  onBoardSettled();
  await finishBoardMove(board);
}
// If two boards lie on top of each other, the ink of the lower one belongs below the upper one: all
// ink is in one single image above the boards, which is why it is cut out there.
const clipDefs = addSvg('svg', { width: 0, height: 0, style: 'position:absolute' }, document.body);
function bringToFront(board) {
  if (drawings.previousElementSibling !== board && listBoards().length > 1) {
    drawings.before(board);
    layerBoards();
  }
}
function layerBoards() {
  const boards = listBoards();
  clipDefs.replaceChildren();
  boards.forEach((board, i) => {
    const above = boards
      .slice(i + 1)
      .filter(
        other =>
          other.left < board.right &&
          board.left < other.right &&
          other.top < board.bottom &&
          board.top < other.bottom,
      );
    elementsOn(board.board)
      .filter(group => group.parentNode === drawings)
      .forEach((group, index) => {
        if (!above.length) {
          if (group.hasAttribute('clip-path')) group.removeAttribute('clip-path');
          return;
        }
        const [scale, dx, dy] = group.placement || ORIGINAL_PLACEMENT,
          toLocalX = value => (value - dx) / scale,
          toLocalY = value => (value - dy) / scale,
          clip = addSvg('clipPath', { id: `aus${i}_${index}` }, clipDefs),
          rectPath = (left, top, right, bottom) =>
            `M${toLocalX(left)},${toLocalY(top)}H${toLocalX(right)}V${toLocalY(bottom)}H${toLocalX(left)}Z`;
        addSvg(
          'path',
          {
            'clip-rule': 'evenodd',
            d:
              rectPath(-9e3, -9e3, 2e4, 2e4) +
              above
                .map(other => rectPath(other.left, other.top, other.right, other.bottom))
                .join(''),
          },
          clip,
        );
        group.setAttribute('clip-path', `url(#aus${i}_${index})`);
      });
  });
}
const listBoards = () =>
  [...document.querySelectorAll('.brett:not(.weg):not(.fremd)')].map(board => ({
    board,
    left: +board.dataset.l,
    top: +board.dataset.o,
    right: +board.dataset.r,
    bottom: +board.dataset.u,
  }));
function boardAreas(forms) {
  // One board per group of close board forms; what touches it (an arrow between two boxes) belongs
  // to it. If there is a board below already, no second one is needed.
  const grow = (area, padding) => ({
      left: area.left - padding,
      top: area.top - padding,
      right: area.right + padding,
      bottom: area.bottom + padding,
    }),
    overlaps = (a, other) =>
      a.left < other.right && other.left < a.right && a.top < other.bottom && other.top < a.bottom;
  const merge = (a, other) => ({
      left: Math.min(a.left, other.left),
      top: Math.min(a.top, other.top),
      right: Math.max(a.right, other.right),
      bottom: Math.max(a.bottom, other.bottom),
    }),
    contains = (a, other) =>
      a.left <= other.left &&
      a.top <= other.top &&
      a.right >= other.right &&
      a.bottom >= other.bottom;
  const present = listBoards();
  const given = forms.filter(form => form.form === 'tafel').map(formBox);
  let groups = forms
    .filter(form => BOARD_FORMS[form.form] && form.form !== 'tafel')
    .map(form => grow(formBox(form), 16))
    .filter(area => ![...present, ...given].some(other => contains(grow(other, 20), area)));
  const others = forms
    .filter(form => !BOARD_FORMS[form.form] && form.x2 !== undefined)
    .map(form => grow(formBox(form), 16));
  for (let hasChanged = true; hasChanged; ) {
    hasChanged = false;
    for (let i = 0; i < groups.length; i++) {
      for (let j = i + 1; j < groups.length; j++)
        if (overlaps(grow(groups[i], 40), groups[j])) {
          groups[i] = merge(groups[i], groups.splice(j--, 1)[0]);
          hasChanged = true;
        }
      for (let j = 0; j < others.length; j++)
        if (overlaps(groups[i], others[j])) {
          groups[i] = merge(groups[i], others.splice(j--, 1)[0]);
          hasChanged = true;
        }
    }
  }
  return [...given, ...groups].map(area => ({
    left: Math.max(area.left, 4),
    top: Math.max(area.top, 4),
    right: Math.min(area.right, innerWidth - 4),
    bottom: Math.min(area.bottom, innerHeight - 4),
  }));
}

// Highlighting and teaching.
async function highlight(group, keys, isInstant, kind = '', isClose = false) {
  // z2, s1, "2,1", diag or the id of a node: everything the form has remembered.
  if (group.model) return group.model.highlight(keys, isClose);
  for (const key of keys)
    for (const spot of [group.spots && group.spots[key]].flat()) {
      if (!spot) continue;
      const margin = spot.hasMargin ? 5 : 0,
        marker = addSvg('rect', {
          class: `marke ${kind}${spot.hasMargin ? ' rand' : ''}`,
          x: spot.left - margin,
          y: spot.top - margin,
          width: spot.right - spot.left + 2 * margin,
          height: spot.bottom - spot.top + 2 * margin,
          rx: Math.min((spot.bottom - spot.top) * 0.24, 12) + margin,
        });
      if (spot.hasMargin) group.append(marker);
      else group.prepend(marker);
      marker.style.transformBox = 'fill-box';
      marker.style.transformOrigin = 'center';
      if (!reducedMotion && !isInstant())
        marker.animate([{ opacity: 0, transform: 'scale(1.08)' }, {}], {
          duration: 240,
          easing: 'cubic-bezier(.34,1.3,.64,1)',
        });
      await runProgress(90, isInstant, () => {});
    }
}
let lessonStep = { number: 0, total: 0 };
function setFocus(isOn) {
  // What is being talked about is bright; what has been discussed steps back.
  for (const group of drawings.querySelectorAll(':scope > g.lektion:not(.weg)'))
    group.classList.toggle('ruht', isOn && !group.classList.contains('kopf'));
}
function showStepDots(board) {
  // How far the explanation is: small dots at the top right of the board.
  board =
    board ||
    document.querySelectorAll('.brett.lektion:not(.weg)')[
      document.querySelectorAll('.brett.lektion:not(.weg)').length - 1
    ];
  if (!board) return;
  let row = board.querySelector('.schritte');
  if (!row) {
    row = document.createElement('div');
    row.className = 'schritte';
    board.append(row);
  }
  if (row.children.length !== lessonStep.total)
    row.replaceChildren(
      ...Array.from({ length: lessonStep.total > 1 ? lessonStep.total : 0 }, () =>
        document.createElement('i'),
      ),
    );
  [...row.children].forEach((dot, i) => {
    dot.className =
      i + 1 < lessonStep.number ? 'vorbei' : i + 1 === lessonStep.number ? 'jetzt' : '';
  });
}
async function pointOut(targets, startChapter) {
  // The teacher shows what is being talked about: the place lights up, the previous one fades.
  const wipesBefore = wipeCount,
    lessonWipesBefore = lessonWipeCount,
    isInstant = () =>
      startChapter !== chapter ||
      wipesBefore !== wipeCount ||
      lessonWipesBefore !== lessonWipeCount;
  for (const element of drawings.querySelectorAll('.gehoben')) {
    element.classList.add('weg');
    setTimeout(() => element.remove(), 240);
  }
  for (const group of drawings.children)
    if (
      group.model &&
      !(targets || []).some(target => target.zoom && target.name === group.dataset.name)
    )
      group.model.highlight([]); // from one part to the next it flies directly
  for (const target of targets || []) {
    if (wipesBefore !== wipeCount || lessonWipesBefore !== lessonWipeCount) return;
    const group = [...drawings.children].findLast(
      element => element.dataset.name === target.name && !element.classList.contains('weg'),
    );
    if (!group) continue;
    group.classList.remove('ruht');
    const box = group.getBBox(),
      onScreen = group.getBoundingClientRect();
    if (!isInstant()) flyTo(onScreen.right + 70, (onScreen.top + onScreen.bottom) / 2);
    if (target.hervor && target.hervor.length)
      await highlight(group, target.hervor, isInstant, 'gehoben', !!target.zoom);
    else {
      const ring = addSvg('g', { class: 'gehoben ring' }, group),
        margin = group.extraMargin || 0;
      await drawStroke(
        ring,
        roughBox(
          box.x - 7 - margin,
          box.y - 6 - margin,
          box.x + box.width + 7 + margin / 3,
          box.y + box.height + 6 + margin,
          13,
        ),
        isInstant,
        320,
      );
    }
    if (!isInstant()) moveBesideDrawing([group]);
  }
  movePen();
}

// Layout: the content arranges itself by the space. Versions and plans are sent by the main program
// (board_arrangement.py) as soon as the mouse is on the board; here is computed for every image which plan
// counts and where everything stands. The same calculation as there, line by line;
// tests/test_einteilung.py compares the two.
const LAYOUT = (() => {
  const MARGIN_X = 28,
    MARGIN_TOP = 26,
    MARGIN_BOTTOM = 26,
    GAP_X = 34,
    GAP_Y = 24,
    TITLE_GAP = 12,
    FULL_HEIGHT = 893,
    MIN_SCALE = 0.2,
    MAX_SCALE = 4.6,
    HALVINGS = 15,
    DETAILS_FROM = 480000,
    STAY_BONUS = 1.06,
    START_SCALE = 1.4,
    CALM_SCALE = 1.05,
    CALM_AREA = 274400,
    TAKEAWAY = 2,
    SKEW_COST = 0.04,
    limit = (value, min, max) => Math.min(Math.max(value, min), max);
  const factorOf = (kind, scale, caps) =>
    kind === 0
      ? Math.min(Math.max(1.1 * Math.min(scale, caps[1]), 0.8), caps[0])
      : Math.min(scale, caps[kind]);
  const capsFor = (width, height, isMixed, firstArea) => {
    let text =
      CALM_SCALE *
      (Math.min(width * height, firstArea) / CALM_AREA) ** 0.175 *
      Math.max((width * height) / firstArea, 1) ** 0.25;
    const top = Math.min(
      START_SCALE * ((width * height) / firstArea) ** 0.45,
      1.2 + 2.2 * Math.min(height / FULL_HEIGHT, 1),
      Math.max(1.3, 1.22 * text),
    );
    text = Math.min(text, top);
    return [
      1.7,
      isMixed ? text : Math.min(1.2 * text, top),
      isMixed ? Math.min(1.2 * text, top) : top,
      isMixed ? text : Math.min(1.15 * text, top),
    ];
  };
  function measure([header, isAcross, groups, versions], parts, scale, caps) {
    const gapScale = limit(scale, 0.6, 1.3),
      gapX = GAP_X * gapScale,
      gapY = GAP_Y * gapScale;
    let width = 0,
      height = 0,
      titleWidth = 0,
      titleHeight = 0;
    if (header) {
      const factor = factorOf(0, scale, caps);
      titleWidth = parts[0].f[versions[0]][0] * factor;
      titleHeight = parts[0].f[versions[0]][1] * factor;
    }
    groups.forEach((members, index) => {
      let groupWidth = 0,
        groupHeight = 0;
      for (const i of members) {
        const factor = factorOf(parts[i].c, scale, caps),
          partWidth = parts[i].f[versions[i]][0] * factor,
          partHeight = parts[i].f[versions[i]][1] * factor;
        if (isAcross) {
          groupWidth = Math.max(groupWidth, partWidth);
          groupHeight += partHeight;
        } else {
          groupWidth += partWidth;
          groupHeight = Math.max(groupHeight, partHeight);
        }
      }
      if (isAcross) {
        groupHeight += gapY * (members.length - 1);
        if (header === 2 && index === 0) {
          groupWidth = Math.max(groupWidth, titleWidth);
          groupHeight += titleHeight + TITLE_GAP;
        }
        width += groupWidth;
        height = Math.max(height, groupHeight);
      } else {
        width = Math.max(width, groupWidth + gapX * (members.length - 1));
        height += groupHeight;
      }
    });
    if (isAcross) width += gapX * (groups.length - 1);
    else height += gapY * (groups.length - 1);
    return header === 1
      ? [Math.max(width, titleWidth), height + titleHeight + TITLE_GAP]
      : [width, height];
  }
  function scaleFor(plan, parts, width, height, caps) {
    const innerWidth = width - 2 * MARGIN_X;
    height -= MARGIN_TOP + MARGIN_BOTTOM;
    let low = MIN_SCALE,
      high = Math.min(MAX_SCALE, Math.max(...parts.slice(1).map(part => caps[part.c]))),
      [usedWidth, usedHeight] = measure(plan, parts, high, caps);
    if (usedWidth <= innerWidth && usedHeight <= height) return high;
    for (let n = 0; n < HALVINGS; n++) {
      const middle = (low + high) / 2;
      [usedWidth, usedHeight] = measure(plan, parts, middle, caps);
      if (usedWidth <= innerWidth && usedHeight <= height) low = middle;
      else high = middle;
    }
    return low;
  }
  const legibility = (plan, parts, scale, caps) =>
    Math.min(
      ...plan[2].flat().map(i => factorOf(parts[i].c, scale, caps) / parts[i].f[plan[3][i]][2]),
    );
  function bestPlan(plans, parts, width, height, caps, current = -1) {
    let choice = -1,
      score = -1,
      bestScale = 0;
    for (const withDetails of [1, 0]) {
      if (
        withDetails &&
        width * height < DETAILS_FROM * (current >= 0 && plans[current][5] ? 0.92 : 1)
      )
        continue;
      plans.forEach((plan, i) => {
        if (plan[5] !== withDetails) return;
        const needed = score / plan[4] / (i === current ? STAY_BONUS : 1);
        if (choice >= 0) {
          if (needed >= MAX_SCALE) return;
          const [usedWidth, usedHeight] = measure(plan, parts, needed, caps);
          if (usedWidth > width - 2 * MARGIN_X || usedHeight > height - MARGIN_TOP - MARGIN_BOTTOM)
            return;
        }
        const scale = scaleFor(plan, parts, width, height, caps),
          readable = legibility(plan, parts, scale, caps);
        if (withDetails && (readable < 1 || scale < 1)) return;
        const [usedWidth, usedHeight] = measure(plan, parts, scale, caps),
          skew = Math.min(
            Math.abs(
              Math.log(
                (Math.max(usedWidth, 1) * (height - MARGIN_TOP - MARGIN_BOTTOM)) /
                  Math.max(usedHeight, 1) /
                  (width - 2 * MARGIN_X),
              ),
            ),
            1.5,
          ),
          points =
            scale *
            plan[4] *
            (1 - SKEW_COST * skew) *
            (readable < 1 ? readable * readable : 1) *
            (i === current ? STAY_BONUS : 1);
        if (points > score + 1e-9) {
          choice = i;
          score = points;
          bestScale = scale;
        }
      });
      if (choice >= 0) break;
    }
    return [choice, bestScale];
  }
  function stretch(part, width, height, partWidth, partHeight) {
    if (!part.d) return [partWidth, partHeight];
    const [maxStretchX, maxStretchY, minRatio, maxRatio] = part.d;
    width = Math.min(Math.max(width, partWidth), maxStretchX * partWidth);
    height = Math.min(Math.max(height, partHeight), maxStretchY * partHeight);
    if (minRatio) height = Math.max(Math.min(height, width / minRatio), partHeight);
    return [Math.max(Math.min(width, maxRatio * height), partWidth), height];
  }
  function placeColumn(
    result,
    members,
    parts,
    versions,
    scale,
    caps,
    x,
    y,
    width,
    height,
    gapY,
    isCentered,
    hasFooter,
  ) {
    const factors = members.map(i => factorOf(parts[i].c, scale, caps)),
      widths = members.map((i, index) => parts[i].f[versions[i]][0] * factors[index]),
      heights = members.map((i, index) => parts[i].f[versions[i]][1] * factors[index]),
      sumOfHeights = () => heights.reduce((sum, height) => sum + height, 0),
      stretchable = members
        .map((i, index) => (parts[i].d ? index : -1))
        .filter(index => index >= 0);
    let rest = height - sumOfHeights() - gapY * (members.length - 1),
      fixed = members.length;
    for (const index of stretchable)
      [widths[index], heights[index]] = stretch(
        parts[members[index]],
        width,
        heights[index] + Math.max(rest, 0) / stretchable.length,
        widths[index],
        heights[index],
      );
    rest = height - sumOfHeights() - gapY * (members.length - 1);
    while (hasFooter && fixed && parts[members[fixed - 1]].r === TAKEAWAY) fixed--;
    const gap =
      fixed < members.length
        ? gapY
        : gapY + Math.max(Math.min(rest / Math.max(members.length - 1, 1), 0.6 * gapY), 0);
    if (isCentered || members.every(i => parts[i].m))
      y += Math.max(height - sumOfHeights() - gap * (members.length - 1), 0) / 2;
    members.forEach((i, index) => {
      if (index === fixed) y += Math.max(rest, 0);
      const isLeft = !(isCentered || parts[i].m);
      result[i] = [
        isLeft ? x : x + (width - widths[index]) / 2,
        y,
        widths[index],
        heights[index],
        factors[index],
        isLeft,
      ];
      y += heights[index] + gap;
    });
  }
  function arrange(plan, parts, width, height, scale, caps) {
    const [header, isAcross, groups, versions] = plan,
      gapScale = limit(scale, 0.6, 1.3),
      gapY = GAP_Y * gapScale,
      result = {},
      innerWidth = width - 2 * MARGIN_X,
      sizeOf = i => {
        const factor = factorOf(parts[i].c, scale, caps);
        return [parts[i].f[versions[i]][0] * factor, parts[i].f[versions[i]][1] * factor, factor];
      };
    let gapX = GAP_X * gapScale,
      y = MARGIN_TOP,
      titleHeight = 0;
    if (header) {
      const [titleWidth, measured, factor] = sizeOf(0);
      titleHeight = measured;
      result[0] = [MARGIN_X, MARGIN_TOP, titleWidth, titleHeight, factor, true];
    }
    if (header === 1) y += titleHeight + TITLE_GAP;
    const space = height - y - MARGIN_BOTTOM,
      sumOf = list => list.reduce((sum, value) => sum + value, 0);
    if (isAcross && groups.length > 1) {
      let widths = groups.map(members => Math.max(...members.map(i => sizeOf(i)[0])));
      if (header === 2) widths[0] = Math.max(widths[0], result[0][2]);
      const rest = innerWidth - sumOf(widths) - gapX * (groups.length - 1),
        hasPicture = groups.map(members => members.some(i => parts[i].b)),
        stretchCount = hasPicture.filter(Boolean).length;
      let x = MARGIN_X;
      if (stretchCount)
        widths = widths.map((size, index) => size + (hasPicture[index] ? rest / stretchCount : 0));
      else gapX += Math.min(Math.max(rest, 0) / groups.length, gapX);
      groups.forEach((members, index) => {
        const offset = header === 2 && index === 0 ? titleHeight + TITLE_GAP : 0;
        placeColumn(
          result,
          members,
          parts,
          versions,
          scale,
          caps,
          x,
          y + offset,
          widths[index],
          space - offset,
          gapY,
          false,
          index === 0 && stretchCount > 0 && !hasPicture[0],
        );
        x += widths[index] + gapX;
      });
      return result;
    }
    if (isAcross || groups.every(members => members.length === 1)) {
      const members = groups.flat();
      placeColumn(
        result,
        members,
        parts,
        versions,
        scale,
        caps,
        MARGIN_X,
        y,
        innerWidth,
        space,
        gapY,
        !header && !members.some(i => parts[i].k),
        false,
      );
      return result;
    }
    let heights = groups.map(members => Math.max(...members.map(i => sizeOf(i)[1])));
    const widths = groups.map(
        members => sumOf(members.map(i => sizeOf(i)[0])) + gapX * (members.length - 1),
      ),
      stretches = groups.map(members => members.some(i => parts[i].d)),
      stretchCount = stretches.filter(Boolean).length;
    let rest = space - sumOf(heights) - gapY * (groups.length - 1);
    if (stretchCount && rest > 0) {
      heights = heights.map(
        (size, index) => size + (stretches[index] ? Math.min(rest / stretchCount, 0.8 * size) : 0),
      );
      rest = space - sumOf(heights) - gapY * (groups.length - 1);
    }
    const gap = gapY + Math.max(Math.min(rest / Math.max(groups.length - 1, 1), 0.6 * gapY), 0);
    groups.forEach((members, index) => {
      const isStretchable = members.map(i => !!parts[i].d),
        count = isStretchable.filter(Boolean).length,
        leftOver = Math.max(innerWidth - widths[index], 0),
        spacing =
          members.length > 1 && !count
            ? gapX + Math.min(leftOver / (members.length + 1), 0.8 * gapX)
            : gapX;
      let x = MARGIN_X;
      members.forEach((i, position) => {
        let [partWidth, partHeight, factor] = sizeOf(i);
        if (isStretchable[position])
          [partWidth, partHeight] = stretch(
            parts[i],
            partWidth + leftOver / count,
            heights[index],
            partWidth,
            partHeight,
          );
        result[i] = [
          x,
          parts[i].r === TAKEAWAY || parts[i].m ? y + (heights[index] - partHeight) / 2 : y,
          partWidth,
          partHeight,
          factor,
          !parts[i].m,
        ];
        x += partWidth + spacing;
      });
      y += heights[index] + gap;
    });
    return result;
  }
  return { capsFor, measure, scaleFor, legibility, bestPlan, arrange };
})();
// How a form stands on the board, without its details, in page pixels: [left, top, font size].
function formOrigin(form) {
  const notes = form.notizen,
    box = formBox(form),
    em = form.gr
      ? form.gr / devicePixelRatio
      : Math.min((box.right - box.left) / form.m[0], (box.bottom - box.top) / form.m[1]),
    left = form.links ? box.left : (box.left + box.right) / 2 - (form.m[0] * em) / 2,
    top = form.links ? box.top : (box.top + box.bottom) / 2 - (form.m[1] * em) / 2;
  return !notes
    ? [left, top, em]
    : notes.wo === 'neben'
      ? [left, form.links ? top : top + ((form.m[1] - notes.h) * em) / 2, em]
      : [form.links ? left : left + ((form.m[0] - notes.b) * em) / 2, top, em];
}
const toRealPixels = (form, placement) => {
  const ratio = devicePixelRatio,
    toX = value =>
      placement[0] * (value - currentScreen.links) + placement[1] * ratio + currentScreen.links,
    toY = value =>
      placement[0] * (value - currentScreen.oben) + placement[2] * ratio + currentScreen.oben;
  return {
    ...form,
    x: toX(form.x),
    y: toY(form.y),
    x2: toX(form.x2),
    y2: toY(form.y2),
    ...(form.gr ? { gr: form.gr * placement[0] } : {}),
  };
};
const MAX_FLYING_WORDS = 140; // more words do not fly one by one: then the new version fades in
function captureParts(group) {
  // Where every word and every stroke can be seen right now, even in the middle of a movement: it
  // goes on from there.
  const placement = group.placement || ORIGINAL_PLACEMENT,
    words = [],
    shapes = new Map(),
    toScreen = ([x, y, em]) => [
      placement[0] * x + placement[1],
      placement[0] * y + placement[2],
      placement[0] * em,
    ];
  if (group.glide)
    for (const run of group.glide.runs)
      for (const word of run.words) {
        const [scale, , , , x, y] = run.current;
        words.push([
          word.word,
          ...toScreen([scale * word.x + x, scale * word.y + y, scale * word.em]),
        ]);
      }
  else
    for (const label of group.querySelectorAll('text:not(.emoji)'))
      for (const word of wordsOf(label))
        words.push([word.word, ...toScreen([word.x, word.y, word.em])]);
  const moving = new Map(
    group.glide ? group.glide.strokes.map(stroke => [stroke.element, stroke.current]) : [],
  );
  for (const element of group.querySelectorAll('path,rect,circle')) {
    if (element.closest('.flug,.gehoben')) continue;
    const kind = element.tagName + '.' + (element.getAttribute('class') || ''),
      box = element.getBBox(),
      [scaleX, , , scaleY, x, y] = moving.get(element) || [1, 0, 0, 1, 0, 0];
    if (!shapes.has(kind)) shapes.set(kind, []);
    shapes
      .get(kind)
      .push([
        placement[0] * (scaleX * box.x + x) + placement[1],
        placement[0] * (scaleY * box.y + y) + placement[2],
        placement[0] * scaleX * box.width,
        placement[0] * scaleY * box.height,
      ]);
  }
  return { words, shapes };
}
function wordsOf(label) {
  // The words of a line, each with its place; with superscript or subscript, or as code, the whole
  // line.
  const em = +label.getAttribute('font-size'),
    y = +label.getAttribute('y'),
    text = label.textContent,
    isWhole = label.children.length > 1 || label.classList.contains('code'),
    result = [];
  if (!text.trim()) return result;
  for (const match of isWhole ? [{ 0: text, index: 0 }] : text.matchAll(/\S+/g)) {
    let x;
    try {
      x = label.getStartPositionOfChar(match.index).x;
    } catch {
      continue;
    }
    result.push({ word: match[0], from: match.index, x, y, em, label });
  }
  return result;
}
// The movement is made by hand, image by image, not with animate(): otherwise Chromium would give
// every word a layer of its own, and with a hundred of them the picture falters (measured: up to
// 0.7 s).
const GLIDE_MS = 360,
  gliders = new Set();
function placeGlide(group, progress) {
  const glide = group.glide,
    eased = 1 - (1 - progress) ** 3,
    rest = 1 - eased;
  for (const run of glide.moving) {
    if (!run.move) continue;
    const [scaleX, scaleY, x, y] = run.move;
    run.current = [eased + scaleX * rest, 0, 0, eased + scaleY * rest, x * rest, y * rest];
    run.element.setAttribute(
      'transform',
      `matrix(${run.current.map(value => value.toFixed(4)).join()})`,
    );
    if (run.isCrossing) run.element.style.opacity = dipOpacity(progress / 0.9).toFixed(3);
  }
  const opacity = clamp(progress * 1.5 - 0.3, 0, 1);
  for (const [element, ownOpacity] of glide.fadingIn)
    element.setAttribute('opacity', (opacity * ownOpacity).toFixed(3));
}
function endGlide(group) {
  const glide = group.glide;
  gliders.delete(group);
  group.glide = null;
  if (!glide) return;
  for (const run of glide.moving) {
    run.element.removeAttribute('transform');
    if (run.isCrossing) run.element.style.opacity = '';
  }
  for (const [element, ownOpacity] of glide.fadingIn)
    if (ownOpacity === 1) element.removeAttribute('opacity');
    else element.setAttribute('opacity', ownOpacity);
  for (const label of glide.hidden) label.style.opacity = '';
  glide.layer.remove();
}
function glideStep(now) {
  for (const group of gliders) {
    const progress = clamp((now - group.glide.startedAt) / GLIDE_MS, 0, 1);
    if (progress >= 1 || !group.isConnected) endGlide(group);
    else placeGlide(group, progress);
  }
  if (gliders.size) requestAnimationFrame(glideStep);
}
function startGlide(group, before) {
  // Every word and every stroke from its old place to the new one; what is new fades in.
  if (reducedMotion) return;
  const words = [...group.querySelectorAll('text:not(.emoji)')].flatMap(wordsOf),
    stock = new Map(),
    fadingIn = [],
    strokes = [],
    runs = [],
    layer = addSvg('g', { class: 'flug' }),
    hidden = new Set();
  for (const [word, ...place] of before.words) {
    if (!stock.has(word)) stock.set(word, []);
    stock.get(word).push(place);
  }
  const fadeIn = element => fadingIn.push([element, +(element.getAttribute('opacity') ?? 1)]);
  if (words.length <= MAX_FLYING_WORDS)
    for (const label of new Set(words.map(word => word.label))) {
      const lineWords = words.filter(word => word.label === label),
        // what stayed together in a line glides as one piece; only where it breaks differently do
        // the words part
        lineRuns = [];
      for (const word of lineWords) {
        const from = (stock.get(word.word) || []).shift(),
          run = lineRuns.at(-1),
          scale = from ? from[2] / word.em : 1,
          move = from ? [scale, scale, from[0] - scale * word.x, from[1] - scale * word.y] : null;
        if (
          run &&
          !run.move === !move &&
          (!move ||
            (Math.abs(run.move[0] - scale) < 0.01 &&
              Math.abs(run.move[2] - move[2]) < 0.12 * from[2] &&
              Math.abs(run.move[3] - move[3]) < 0.12 * from[2]))
        )
          run.words.push(word);
        else lineRuns.push({ words: [word], move, current: [1, 0, 0, 1, 0, 0] });
      }
      if (lineRuns.length === 1) lineRuns[0].element = label;
      else {
        hidden.add(label);
        const colorGroup = label.closest('[class^=f-]'),
          parent =
            colorGroup && colorGroup !== group
              ? addSvg('g', { class: colorGroup.getAttribute('class') }, layer)
              : layer;
        for (const run of lineRuns) {
          const word = run.words[0],
            lastWord = run.words.at(-1);
          run.element = addSvg(
            'text',
            {
              class: label.getAttribute('class') || '',
              x: word.x,
              y: word.y,
              'font-size': word.em,
            },
            parent,
          );
          run.element.textContent = label.textContent.slice(
            word.from,
            lastWord.from + lastWord.word.length,
          );
        }
      }
      for (const run of lineRuns) if (!run.move) fadeIn(run.element);
      runs.push(...lineRuns);
    }
  else for (const label of group.querySelectorAll('text:not(.emoji)')) fadeIn(label);
  const byKind = new Map();
  for (const element of group.querySelectorAll('path,rect,circle')) {
    if (element.closest('.gehoben')) continue;
    const kind = element.tagName + '.' + (element.getAttribute('class') || '');
    if (!byKind.has(kind)) byKind.set(kind, []);
    byKind.get(kind).push(element);
  }
  for (const [kind, list] of byKind) {
    const previous = before.shapes.get(kind) || [];
    list.forEach((element, i) => {
      const old = previous.length === list.length && previous[i],
        box = element.getBBox();
      if (!old || old[2] + old[3] < 1 || box.width + box.height < 1) return fadeIn(element);
      const scaleX = box.width > 1 && old[2] > 1 ? old[2] / box.width : 1,
        scaleY = box.height > 1 && old[3] > 1 ? old[3] / box.height : 1;
      if (
        Math.abs(scaleX - 1) + Math.abs(scaleY - 1) < 0.002 &&
        Math.hypot(old[0] - box.x, old[1] - box.y) < 0.5
      )
        return;
      strokes.push({
        element,
        current: [1, 0, 0, 1, 0, 0],
        move: [scaleX, scaleY, old[0] - scaleX * box.x, old[1] - scaleY * box.y],
      });
    });
  }
  for (const element of group.querySelectorAll('.emoji')) fadeIn(element);
  for (const run of runs)
    if (run.move) {
      const word = run.words[0];
      run.isCrossing =
        Math.hypot(
          run.move[0] * word.x + run.move[2] - word.x,
          run.move[1] * word.y + run.move[3] - word.y,
        ) >
        0.8 * word.em;
    }
  for (const label of hidden) label.style.opacity = 0;
  group.append(layer);
  group.glide = {
    runs,
    strokes,
    moving: [...runs, ...strokes].filter(
      run =>
        run.move &&
        (Math.abs(run.move[0] - 1) + Math.abs(run.move[1] - 1) > 0.002 ||
          Math.hypot(run.move[2], run.move[3]) > 0.5),
    ),
    fadingIn,
    hidden,
    layer,
    startedAt: performance.now(),
  };
  placeGlide(group, 0);
  if (!gliders.size) requestAnimationFrame(glideStep);
  gliders.add(group);
}
async function redrawForm(group, form, isSoft = true) {
  // The same form in another version or in a box of another shape: set anew, and everything glides
  // there. Between two images, one never sees an empty place.
  const before = isSoft && !reducedMotion ? captureParts(group) : null;
  if (group.glide) endGlide(group);
  group.replaceChildren();
  group.removeAttribute('transform');
  if (group.classList.contains('taucht')) setFaded(group, 1);
  group.placement = null;
  group.spots = {};
  await drawForm(group, form, () => true);
  if (before && group.isConnected) startGlide(group, before);
}

// The same board in another box: at the mouse (bedienung.js).
const formNumbers = board =>
  elementsOn(board)
    .filter(element => element.dataset.nr && !element.classList.contains('kopf'))
    .map(element => element.dataset.nr)
    .sort()
    .join();
const layoutOf = board =>
  board.layout &&
  board.layout.formNumbers === formNumbers(board) &&
  !board.classList.contains('weg')
    ? board.layout
    : null;
function requestLayout(board) {
  // Versions and plans of this board, before it is grabbed. If they do not arrive, it grows or
  // shrinks as a whole.
  if (layoutOf(board) || performance.now() - (board.askedAt || -1e9) < 900) return;
  const header = elementsOn(board).find(
    element => element.dataset.nr && element.classList.contains('kopf'),
  );
  if (!header) return;
  board.askedAt = performance.now();
  console.log('EINTEILUNG:' + JSON.stringify({ nr: header.dataset.nr }));
}
function setLayout(message) {
  const header = byNumber([message.nr])[0],
    board = header && header.board;
  if (!board) return;
  if (!message.formen) {
    board.layout = null;
    return;
  }
  message.mass /= devicePixelRatio;
  message.formNumbers = message.formen
    .slice(1)
    .map(form => form.nr)
    .filter(number => number[0] !== '+')
    .sort()
    .join();
  message.elements = message.formen.map((form, i) => (i ? byNumber([form.nr])[0] : header));
  message.elements.forEach((element, i) => {
    if (element) element.version = message.formen[i].jetzt;
  });
  board.layout = message;
}
const readability = (layout, width, height) => {
  const caps = LAYOUT.capsFor(width, height, layout.gemischt, layout.zuerst),
    [planIndex, scale] = LAYOUT.bestPlan(
      layout.plaene,
      layout.teile,
      width,
      height,
      caps,
      layout.jetzt,
    );
  return LAYOUT.legibility(layout.plaene[planIndex], layout.teile, scale, caps);
};
function readableSize(layout, width, height, [widthBefore, heightBefore], [maxWidth, maxHeight]) {
  // It does not get smaller than one can read: made narrow, it gets higher instead, made flat,
  // wider. widthBefore, heightBefore: how it was when it was grabbed; maxWidth, maxHeight: there is
  // no more screen there.
  if (!layout) return [width, height];
  const unit = layout.mass,
    wanted = layout.limit ?? 1;
  width /= unit;
  height /= unit;
  if (readability(layout, width, height) >= wanted) return [width * unit, height * unit];
  const change = [
    0.2 + Math.abs(Math.log((width * unit) / widthBefore)),
    0.2 + Math.abs(Math.log((height * unit) / heightBefore)),
  ];
  let best = null,
    lowest = Infinity,
    direction = 0; // what the user changes is meant that way
  [
    [1, 0],
    [0, 1],
    [1, 1],
  ].forEach(([isWide, isHigh], index) => {
    let low = 1,
      high = 5;
    const sizeAt = scale => [isWide ? width * scale : width, isHigh ? height * scale : height];
    if (readability(layout, ...sizeAt(high)) < wanted) return;
    for (let i = 0; i < 9; i++) {
      const middle = (low + high) / 2;
      if (readability(layout, ...sizeAt(middle)) >= wanted) high = middle;
      else low = middle;
    }
    const size = sizeAt(high),
      cost =
        (change[0] * Math.log(size[0] / width) + change[1] * Math.log(size[1] / height)) *
          (layout.direction === index ? 0.7 : 1) +
        (size[0] * unit > maxWidth || size[1] * unit > maxHeight ? 9 : 0);
    if (cost < lowest) {
      lowest = cost;
      best = size;
      direction = index;
    }
  });
  layout.direction = direction;
  return best
    ? [Math.min(best[0] * unit, maxWidth), Math.min(best[1] * unit, maxHeight)]
    : [width * unit, height * unit];
}
const SETTLE_S = 0.5; // seconds until everything is at its new place
function applyLayout(board, [left, top, right, bottom], isFinal = false) {
  // Everything on the board to its place in this box; true: something is still gliding. While
  // dragging, the writing grows in small steps: Chromium measures every text anew for every size.
  // Meanwhile something is on it that has to stay in its place: the main program puts it right
  // after it is released.
  if (!board.layout) {
    setBoardBox(board, left, top, right, bottom);
    return false;
  }
  const layout = board.layout,
    unit = layout.mass,
    width = (right - left) / unit,
    height = (bottom - top) / unit,
    caps = LAYOUT.capsFor(width, height, layout.gemischt, layout.zuerst),
    [planIndex, exactScale] = LAYOUT.bestPlan(
      layout.plaene,
      layout.teile,
      width,
      height,
      caps,
      layout.jetzt,
    ),
    scale = isFinal ? exactScale : Math.floor(exactScale * 60) / 60,
    plan = layout.plaene[planIndex],
    places = LAYOUT.arrange(plan, layout.teile, width, height, scale, caps),
    now = performance.now(),
    hasChanged = planIndex !== layout.jetzt,
    ratio = devicePixelRatio;
  let isLively = false;
  layout.jetzt = planIndex;
  layout.choice = [planIndex, scale];
  setBoardBox(board, left, top, right, bottom);
  layout.elements.forEach((element, i) => {
    if (!element || !element.isConnected || element.classList.contains('weg') || !places[i]) return;
    const part = layout.formen[i],
      version = plan[3][i],
      [x, y, partWidth, partHeight, factor, isLeft] = places[i],
      pageX = left + x * unit,
      pageY = top + y * unit,
      toReal = (value, offset) => value * ratio + offset;
    if (!i) {
      // The title: in lines where the plan wants it.
      const em = part.gr * factor * unit,
        lines = part.f[version].titelzeilen,
        before = element.form && element.form.titel,
        target = {
          form: 'tafel',
          text: part.text,
          nr: layout.nr,
          x: toReal(left, currentScreen.links),
          y: toReal(top, currentScreen.oben),
          x2: toReal(right, currentScreen.links),
          y2: toReal(bottom, currentScreen.oben),
          titel: {
            z: lines,
            gr: em * ratio,
            x: x * unit * ratio,
            y: y * unit * ratio,
            b: partWidth * unit * ratio * 1.12,
          },
        };
      if (element.version !== version || !before) {
        element.version = version;
        redrawForm(element, target);
        return;
      }
      const origin = toPage(element.form.x, element.form.y),
        resize = (em * ratio) / before.gr;
      isLively =
        settle(
          element,
          [
            resize,
            pageX - resize * (origin[0] + before.x / ratio),
            pageY - resize * (origin[1] + before.y / ratio),
          ],
          hasChanged,
          now,
          isFinal,
        ) || isLively;
      return;
    }
    const variant = part.f[version].form
        ? part.f[version]
        : { ...element.form, notizen: null, ...part.f[version] },
      em = (layout.teile[i].f[version][0] / variant.m[0]) * factor * unit,
      target = {
        ...variant,
        nr: part.nr,
        x: toReal(pageX, currentScreen.links),
        y: toReal(pageY, currentScreen.oben),
        x2: toReal(pageX + partWidth * unit, currentScreen.links),
        y2: toReal(pageY + partHeight * unit, currentScreen.oben),
        gr: em * ratio,
        frei: true,
        links: isLeft,
      },
      baseOf = version => (version >= part.ab ? version - part.ab : version);
    if (layout.teile[i].d) {
      // A graph fills its box, its writing stays: it is made anew at every size.
      const oldBox = formBox(element.form),
        placement = element.placement || ORIGINAL_PLACEMENT,
        fits =
          Math.abs((oldBox.right - oldBox.left) * placement[0] - partWidth * unit) < 0.6 &&
          Math.abs((oldBox.bottom - oldBox.top) * placement[0] - partHeight * unit) < 0.6 &&
          Math.abs(element.form.gr * placement[0] - target.gr) < 0.2 &&
          !!element.form.notizen === !!variant.notizen;
      element.version = version;
      if (
        !fits &&
        (isFinal || hasChanged || now - (element.lastRedraw || 0) > (element.redrawMs || 0) * 2.5)
      ) {
        element.lastRedraw = now;
        redrawForm(element, target, hasChanged).then(() => {
          element.redrawMs = performance.now() - now;
        });
        return;
      }
      const resize = Math.min(
        (partWidth * unit) / (oldBox.right - oldBox.left),
        (partHeight * unit) / (oldBox.bottom - oldBox.top),
      );
      isLively =
        settle(
          element,
          [
            resize,
            pageX + (partWidth * unit) / 2 - (resize * (oldBox.left + oldBox.right)) / 2,
            pageY + (partHeight * unit) / 2 - (resize * (oldBox.top + oldBox.bottom)) / 2,
          ],
          hasChanged,
          now,
          isFinal,
        ) || isLively;
      if (!fits) isLively = true;
      return;
    }
    if (
      baseOf(element.version) !== baseOf(version) ||
      ((part.form === 'formel' || part.form === 'matrix') && !!element.form.links !== !!isLeft)
    ) {
      element.version = version;
      redrawForm(element, target);
      return;
    }
    const oldOrigin = formOrigin(element.form);
    // Only the details come or go.
    if (element.version !== version) {
      element.version = version;
      updateNotes(element, variant, oldOrigin);
    }
    const newOrigin = formOrigin(target),
      resize = newOrigin[2] / oldOrigin[2];
    isLively =
      settle(
        element,
        [resize, newOrigin[0] - resize * oldOrigin[0], newOrigin[1] - resize * oldOrigin[1]],
        hasChanged,
        now,
        isFinal,
      ) || isLively;
  });
  return isLively;
}
function updateNotes(element, variant, [left, top, em]) {
  // The form itself stays as it is drawn.
  for (const child of element.querySelectorAll(':scope > .notizen')) child.remove();
  const notes = variant.notizen,
    ratio = devicePixelRatio,
    width = notes ? notes.b : variant.m[0],
    height = notes ? notes.h : variant.m[1],
    isLeft = element.form.links,
    fullLeft =
      notes && notes.wo !== 'neben' && !isLeft ? left - ((variant.m[0] - notes.b) * em) / 2 : left,
    fullTop =
      notes && notes.wo === 'neben' && !isLeft ? top - ((variant.m[1] - notes.h) * em) / 2 : top;
  const form = (element.form = {
    ...element.form,
    notizen: notes || null,
    m: variant.m,
    gr: em * ratio,
    x: fullLeft * ratio + currentScreen.links,
    y: fullTop * ratio + currentScreen.oben,
    x2: (fullLeft + variant.m[0] * em) * ratio + currentScreen.links,
    y2: (fullTop + variant.m[1] * em) * ratio + currentScreen.oben,
  });
  if (notes)
    drawNotes(
      element,
      {
        ...form,
        notizen: {
          ...notes,
          em,
          core: { left, top, right: left + width * em, bottom: top + height * em },
          left: fullLeft,
          top: fullTop,
          right: fullLeft + variant.m[0] * em,
          bottom: fullTop + variant.m[1] * em,
        },
      },
      () => false,
    );
}
function settle(element, placement, hasChanged, now, isFinal) {
  // To its place; if the plan changed, it glides from where it just was.
  if (hasChanged && !reducedMotion) {
    const before = element.placement || ORIGINAL_PLACEMENT;
    element.settling = { offset: before.map((value, i) => value - placement[i]), startedAt: now };
    const box = element.getBBox(),
      middleX = box.x + box.width / 2,
      middleY = box.y + box.height / 2;
    element.settling.isCrossing =
      Math.hypot(
        element.settling.offset[0] * middleX + element.settling.offset[1],
        element.settling.offset[0] * middleY + element.settling.offset[2],
      ) > FAR_PX;
  }
  if (element.settling) {
    if (element.settling.isCrossing || element.classList.contains('taucht'))
      setFaded(
        element,
        !element.settling.isCrossing || (isFinal && reducedMotion)
          ? 1
          : dipOpacity((now - element.settling.startedAt) / 340),
      );
    const seconds = (now - element.settling.startedAt) / 1000,
      share =
        seconds >= SETTLE_S || (isFinal && reducedMotion)
          ? 0
          : (1 + 13 * seconds) * Math.exp(-13 * seconds) * (1 - seconds / SETTLE_S);
    if (share <= 0) element.settling = null;
    else placement = placement.map((value, i) => value + element.settling.offset[i] * share);
  }
  setPlacement(element, placement);
  return !!element.settling;
}
function dragTrial(message) {
  // "Check yourself": the same calculation as at the mouse, back and forth through all layouts
  // while stage.py counts the images.
  const board = listBoards().findLast(board => layoutOf(board.board));
  if (!board) return answer({ art: 'ziehprobe', nr: message.nr, ok: false, grund: 'keine Tafel' });
  const startedAt = performance.now(),
    duration = clamp(+message.ms || 2000, 200, 8000),
    plans = new Set();
  const step = () => {
    if (!layoutOf(board.board)) return;
    const progress = (performance.now() - startedAt) / duration,
      width = Math.min(board.right - board.left, 1500),
      height = board.bottom - board.top,
      share =
        progress >= 1
          ? 1
          : 0.72 +
            0.28 * Math.cos(progress * 4 * Math.PI) +
            0.12 * Math.sin(progress * 6 * Math.PI);
    applyLayout(
      board.board,
      progress >= 1
        ? [board.left, board.top, board.right, board.bottom]
        : [
            board.left,
            board.top,
            board.left + width * share,
            board.top + height * (1.5 - 0.5 * share) * 0.8,
          ],
    );
    plans.add(board.board.layout.jetzt);
    if (progress < 1) requestAnimationFrame(step);
    else {
      finishGlide(board.board);
      answer({ art: 'ziehprobe', nr: message.nr, ok: true, plaene: plans.size });
    }
  };
  requestAnimationFrame(step);
}
async function finishGlide(board) {
  // Released: what is still gliding arrives.
  while (
    board.layout &&
    board.isConnected &&
    !board.classList.contains('weg') &&
    elementsOn(board).some(element => element.settling)
  ) {
    await new Promise(requestAnimationFrame);
    const box = board.dataset;
    if (applyLayout(board, [+box.l, +box.o, +box.r, +box.u]) === false) break;
  }
}
