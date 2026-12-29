// The reading bar (dirigent/reading_bar.py): a wide glass over the line that matters right now,
// made of the same glass as the magnifier (aurora_lupe.js).
// wie 'stimme': Morph reads aloud. Aurora flies there and becomes the bar, which glides along with
// the voice line by line. satz: where this sentence is; dauer: how long it is heard.
// wie 'maus': she hands it over and stays at home, so that she can listen, think and ask. The bar
// lies on the line nearest to the mouse and moves with it.
// It never takes a click (pointer-events: none, and it is in no list of click areas): click, wheel
// and selection belong to the window below. At rest it costs no frames.
const BAR_WIDTH = 1100,
  BAR_HEIGHT = [52, 118],
  BAR_CLOSED = 30.5;
let readingBar = null;
class Spring1D {
  constructor(x, stiffness, damping = 1) {
    Object.assign(this, { x, target: x, speed: 0, stiffness, damping });
  }
  advance(dt) {
    if (reducedMotion) {
      this.x = this.target;
      this.speed = 0;
      return;
    }
    const steps = Math.max(1, Math.ceil(dt / 0.004)),
      step = dt / steps;
    for (let i = 0; i < steps; i++) {
      this.speed +=
        (this.stiffness * this.stiffness * (this.target - this.x) -
          2 * this.damping * this.stiffness * this.speed) *
        step;
      this.x += this.speed * step;
    }
  }
  get isResting() {
    return Math.abs(this.target - this.x) < 0.05 && Math.abs(this.speed) < 0.5;
  }
}
class ReadingBar {
  constructor(mode) {
    Object.assign(this, {
      mode,
      image: null,
      imageArea: null,
      lines: [],
      parts: [],
      startedAt: 0,
      duration: 1,
      zoom: 2,
      isClosing: false,
      isOpen: false,
      lastFrame: 0,
      frame: 0,
      isHerself: false,
      request: 0,
      mass: '',
    });
    this.element = document.createElement('div');
    this.element.className = 'stab';
    this.element.setAttribute('aria-hidden', 'true');
    this.canvas = document.createElement('canvas');
    this.element.append(this.canvas);
    drawings.before(this.element);
    this.openness = new Spring1D(0, 13, 0.86);
    this.x = new Spring1D(figureAt.x, 30);
    this.y = new Spring1D(figureAt.y, 30);
    this.focus = new Spring1D(figureAt.x, 30);
    this.zoomSpring = new Spring1D(2, 11.5);
    this.width = new Spring1D(300, 11.5);
    this.height = new Spring1D(40, 11.5);
  }
  update(message) {
    if (Number.isFinite(message.mal)) this.zoom = message.mal;
    const lines = Array.isArray(message.zeilen) ? message.zeilen.map(toPageBox) : null;
    // Safety net: it goes away if nothing is heard any more.
    if (Array.isArray(message.satz)) {
      this.parts = message.satz.map(toPageBox);
      this.startedAt = performance.now() - (message.schon || 0) * 1000;
      this.duration = Math.max(message.dauer || 1, 0.1) * 1000;
      clearTimeout(this.timeout);
      this.timeout = setTimeout(() => this.close(), this.duration + 15000);
    }
    // Image and lines belong together.
    if (
      typeof message.bild === 'string' &&
      message.bild.startsWith('data:image/') &&
      Array.isArray(message.von)
    ) {
      const image = new Image(),
        request = ++this.request;
      image.src = message.bild;
      image.decode().then(
        () => {
          if (this.isClosing || request !== this.request || readingBar !== this) return;
          this.image = image;
          this.imageArea = toPageBox(message.von);
          if (lines) this.lines = lines;
          if (!this.isOpen) this.open();
          this.wake();
        },
        () => {},
      );
    } else if (lines) this.lines = lines;
    this.wake();
  }
  locate() {
    // [x that belongs in the middle, y of the line's middle, the line], in page pixels.
    // With no line nearby it moves freely with the mouse.
    if (this.mode === 'maus') {
      const nearest = this.lines.reduce((best, line) => {
        const distance = Math.abs(line[1] + line[3] / 2 - pointer.y);
        return distance < (best ? best[1] : Math.max(1.5 * line[3], 26)) ? [line, distance] : best;
      }, null);
      return [
        pointer.x,
        nearest ? nearest[0][1] + nearest[0][3] / 2 : pointer.y,
        nearest && nearest[0],
      ];
    }
    const parts = this.parts;
    if (!parts.length) return null;
    let spoken =
        clamp((performance.now() - this.startedAt) / this.duration, 0, 1) *
        parts.reduce((sum, line) => sum + line[2], 0),
      i = 0;
    while (i < parts.length - 1 && spoken > parts[i][2]) spoken -= parts[i++][2];
    const part = parts[i],
      line =
        this.lines.find(
          line => Math.abs(line[1] + line[3] / 2 - part[1] - part[3] / 2) < part[3] * 0.5,
        ) || part;
    return [part[0] + Math.min(spoken, part[2]), part[1] + part[3] / 2, line];
  }
  aim(instantly) {
    const target = this.locate();
    if (!target) return;
    const [x, y, line] = target,
      zoom = this.zoom,
      lineHeight = line ? line[3] : 22,
      available = innerWidth - 24,
      longest = Math.max(...this.lines.map(item => item[2]), line ? line[2] : 0),
      width =
        this.mode === 'maus'
          ? Math.min(available, BAR_WIDTH * Math.max(1, figureScale) * 0.72)
          : clamp(
              longest * zoom + 66,
              200,
              Math.min(available, Math.max(BAR_WIDTH, innerWidth * 0.6)),
            );
    this.zoomSpring.target = zoom;
    this.width.target = width;
    this.height.target = clamp(lineHeight * zoom * 1.5, ...BAR_HEIGHT);
    const half = width / 2 + 12;
    // What is under the mouse stays under the mouse.
    // A line that does not fit moves through the glass with the voice. A short one keeps its
    // distance to the left edge of the page: centred, the glass would show what lies beyond the
    // image, which is nothing.
    if (this.mode === 'maus') {
      this.x.target = clamp(x, half, innerWidth - half);
      this.focus.target = x - (x - this.x.target) / zoom;
    } else {
      const reach = (width / 2 - 30) / zoom,
        fits = line[2] * zoom + 60 <= width,
        [viewLeft, , viewWidth] = this.imageArea,
        halfView = Math.min(width / 2 / zoom, viewWidth / 2),
        center = fits
          ? clamp(
              clamp(line[0] + line[2] / 2, viewLeft + halfView, viewLeft + viewWidth - halfView),
              line[0] + line[2] - reach,
              line[0] + reach,
            )
          : clamp(x, line[0] + reach, line[0] + line[2] - reach);
      this.focus.target = center;
      this.x.target = clamp(center, half, innerWidth - half);
    }
    this.y.target = clamp(y, this.height.target / 2 + 8, innerHeight - this.height.target / 2 - 8);
    this.lineY = y;
    for (const item of [this.zoomSpring, this.width, this.height])
      if (instantly) item.x = item.target;
    if (instantly) {
      this.focus.x = this.focus.target;
    }
  }
  open() {
    this.isOpen = true;
    this.aim(true);
    const open = () => {
      if (readingBar !== this || this.isClosing) return;
      this.openness.target = 1;
      this.wake();
    };
    if (this.mode === 'stimme') {
      const arrival = flight.work.becomeBar(this.x.target, this.y.target);
      if (arrival) {
        this.isHerself = true;
        this.x.x = this.x.target;
        this.y.x = this.y.target;
        arrival.then(arrived => {
          if (arrived) {
            this.draw();
            flight.figure.style.visibility = 'hidden';
            open();
          } else if (this.isHerself) this.dismiss();
        });
        return;
      }
      this.x.x = this.x.target;
      this.y.x = this.y.target;
    }
    open();
  }
  wake() {
    if (this.frame || !this.isOpen) return;
    this.lastFrame = performance.now();
    this.frame = requestAnimationFrame(now => this.onFrame(now));
  }
  onFrame(now) {
    this.frame = 0;
    if (readingBar !== this) return;
    const dt = clamp((now - this.lastFrame) / 1000, 0.001, 0.05);
    this.lastFrame = now;
    if (!this.isClosing) this.aim();
    else if (this.mode === 'maus') {
      this.x.target = figureAt.x;
      this.y.target = figureAt.y;
    }
    const followsMouse = this.mode === 'maus',
      springs = [
        this.x,
        this.y,
        this.focus,
        this.zoomSpring,
        this.width,
        this.height,
        this.openness,
      ];
    this.x.stiffness =
      this.y.stiffness =
      this.focus.stiffness =
        followsMouse ? (this.openness.x > 0.8 && !this.isClosing ? 46 : 15) : 13;
    for (const spring of springs) spring.advance(dt);
    if (this.isClosing && this.openness.x < 0.04) return this.remove();
    if (this.openness.target || this.openness.x > 0) this.draw();
    if (
      this.isClosing ||
      !springs.every(spring => spring.isResting) ||
      (!followsMouse && this.parts.length && now < this.startedAt + this.duration)
    )
      this.wake();
  }
  draw() {
    const openness = clamp(this.openness.x, 0, 1.06),
      unit = (120 * figureScale) / 128,
      closedSize = this.mode === 'maus' ? 9 : BAR_CLOSED,
      halfSize = [
        closedSize * unit + (this.width.x / 2 - closedSize * unit) * openness,
        closedSize * unit + (this.height.x / 2 - closedSize * unit) * openness,
      ],
      width = 2 * Math.ceil((this.width.target / 2) * 1.06 + 4),
      height = 2 * Math.ceil(Math.max((this.height.target / 2) * 1.06 + 4, closedSize * unit));
    this.element.style.transform = `translate(${(this.x.x - width / 2).toFixed(2)}px,${(this.y.x - height / 2).toFixed(2)}px)`;
    const focus = [this.focus.x, (this.lineY ?? this.y.x) + this.y.x - this.y.target],
      glass = {
        width,
        height,
        halfSize,
        radius: 1e4,
        bevel: Math.max(halfSize[1] * 0.3, 6),
        image: this.image,
        area: this.imageArea,
        center: focus,
        zoom: Math.max(this.zoomSpring.x, 1.05),
        clarity: smoothstep(0.1, 0.8, openness),
      };
    glass.radius = Math.min(...halfSize);
    if (drawGlass(this.canvas, glass)) {
      if (this.sheet) {
        this.sheet.remove();
        this.sheet = null;
      }
      return;
    }
    const sheet = (this.sheet ||= this.element.appendChild(
        Object.assign(document.createElement('div'), { className: 'blatt' }),
      )),
      zoom = this.zoomSpring.x;
    Object.assign(sheet.style, {
      left: width / 2 - halfSize[0] + 'px',
      top: height / 2 - halfSize[1] + 'px',
      width: 2 * halfSize[0] + 'px',
      height: 2 * halfSize[1] + 'px',
      borderRadius: halfSize[1] + 'px',
      backgroundImage: `url(${this.image.src})`,
      backgroundSize: `${this.imageArea[2] * zoom}px ${this.imageArea[3] * zoom}px`,
      backgroundPosition: `${(this.imageArea[0] - focus[0]) * zoom + halfSize[0] - 2}px ${(this.imageArea[1] - focus[1]) * zoom + halfSize[1] - 2}px`,
    });
  }
  close() {
    if (this.isClosing) return;
    this.isClosing = true;
    if (!this.isOpen) return this.remove();
    this.openness.target = 0;
    this.openness.stiffness = 17;
    this.openness.damping = 1;
    this.wake();
  }
  // She takes it back.
  remove() {
    clearTimeout(this.timeout);
    if (readingBar === this) readingBar = null;
    cancelAnimationFrame(this.frame);
    this.element.remove();
    if (!flight) return;
    if (this.isHerself) {
      this.isHerself = false;
      if (flight.work.activity === 'stab') {
        flight.home.moveTo(this.x.x, this.y.x);
        flight.work.goHome();
      }
      flight.figure.style.visibility = '';
    } else if (this.isOpen && this.mode === 'maus' && !flight.isOut && !flight.work.isOn)
      flight.figure.nudge(0.35);
  }
  // At once: she is needed elsewhere, or the stage moves to another screen.
  dismiss() {
    clearTimeout(this.timeout);
    if (this.isHerself && flight) {
      if (flight.work.activity === 'stab') flight.home.moveTo(this.x.x, this.y.x);
      flight.figure.style.visibility = '';
    }
    this.isHerself = false;
    if (readingBar === this) readingBar = null;
    cancelAnimationFrame(this.frame);
    this.element.remove();
  }
}
handlers.stab = message => {
  if (!message.an || !flight) {
    if (readingBar) readingBar.close();
    return;
  }
  const mode = message.wie === 'maus' ? 'maus' : 'stimme';
  // not needed under the mouse: she flies home
  if (readingBar && (readingBar.mode !== mode || readingBar.isClosing))
    readingBar[mode === 'maus' ? 'remove' : 'dismiss']();
  if (!readingBar) {
    if (!message.bild || (mode === 'stimme' && restMode === 'weg')) return;
    readingBar = new ReadingBar(mode);
  }
  readingBar.update(message);
};
{
  const previous = { maus: handlers.maus, schirm: handlers.schirm };
  handlers.maus = message => {
    previous.maus(message);
    if (readingBar && readingBar.mode === 'maus') readingBar.wake();
  };
  handlers.schirm = message => {
    const before = screenKey();
    previous.schirm(message);
    if (readingBar && screenKey() !== before) readingBar.dismiss();
  };
}
